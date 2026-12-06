"""Importa documentos de uma pasta de origem para um cofre Karu v2.

Porta da esteira de ingestão em lote da v1 (`ingestor.py` + `lote.py`), adaptada para os
contratos da v2:

- Nunca altera, move ou apaga nada na pasta de origem (somente leitura por descritor).
- Nomes de arquivos no cofre e no storage seguem `karu.nomes.nome_do_titulo` (ASCII minúsculo
  com hífen).
- Toda escrita no cofre passa pelo núcleo (`karu.nucleo.cofre.Cofre`) com trava, validação de
  frontmatter, proteção de `## Nas minhas palavras` e recibo em `_karu/recibos/`.
- Execução idempotente: manifesto com SHA-256 + conferência de existência evitam duplicatas ao
  rodar novamente.
- Classificação opcional (`--classificar`) em `nota`, `projeto` ou `area`, por heurística local
  (custo zero) ou assistida por IA passando sempre por `karu.ia.custo.ProvedorGuardado`.

Uso:
    uv run python scripts/importar_documentos.py <pasta_origem> \\
        --cofre <pasta_cofre> --ambiente <ambiente> [--autor <pessoa>] \\
        [--storage <pasta_storage>] [--classificar] [--dry-run] [--limite N]
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import stat
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from karu.escrita import Escritor
from karu.ia.chave import ler_chave
from karu.ia.custo import (
    PRECO_DESCONHECIDO,
    PRECOS_PADRAO,
    Controle,
    ProvedorGuardado,
    TetoEstourado,
    Tetos,
)
from karu.ia.orcamento import Orcamento
from karu.ia.provedor import (
    Configuracao,
    ErroProvedor,
    Provedor,
    ProvedorOpenAI,
    Texto,
    TransporteHttp,
)
from karu.nomes import nome_do_titulo, wikilink
from karu.nucleo.cofre import Cofre, autoria_pessoa

TipoClassificado = Literal["nota", "projeto", "area"]
PASTA_POR_TIPO: dict[TipoClassificado, str] = {
    "nota": "notas",
    "projeto": "projetos",
    "area": "areas",
}

EXTENSOES_TEXTO = frozenset({".md", ".txt"})
EXTENSOES_DOCUMENTO = frozenset({".pdf", ".docx", ".epub", ".djvu", ".mobi"})
EXTENSOES_VIDEO = frozenset({".mp4", ".mkv", ".avi", ".mov", ".webm"})
EXTENSOES_AUDIO = frozenset({".mp3", ".wav", ".m4a", ".ogg"})
EXTENSOES_IMAGEM = frozenset({".png", ".jpg", ".jpeg", ".webp"})
EXTENSOES_SUPORTADAS = (
    EXTENSOES_TEXTO | EXTENSOES_DOCUMENTO | EXTENSOES_VIDEO | EXTENSOES_AUDIO | EXTENSOES_IMAGEM
)

LIMITE_TEXTO_EXTRAIDO = 20_000
LIMITE_PREVIA_LINHAS = 8
MAX_PAGINAS_PDF = 10

_PALAVRAS_PROJETO = (
    "prazo",
    "entrega",
    "cronograma",
    "projeto",
    "etapa",
    "etapas",
    "meta",
    "marco",
    "orcamento",
    "reforma",
    "viagem",
    "lancamento",
)
_PALAVRAS_AREA = (
    "rotina",
    "governanca",
    "recorrente",
    "semanal",
    "mensal",
    "politica",
    "manual",
    "operacao",
    "manutencao",
    "saude",
    "financeiro",
    "atendimento",
)


@dataclass(frozen=True)
class TextoExtraido:
    texto: str
    paginas: int | None = None
    metodo: str = "metadados"
    observacao: str = ""


@dataclass(frozen=True)
class ItemImportado:
    relativo_origem: str
    status: Literal["importado", "ja_importado", "dry_run", "erro"]
    slug: str = ""
    arquivo_storage: str | None = None
    ficha_fonte: str | None = None
    recibo_ficha: str | None = None
    nota_classificada: str | None = None
    tipo_classificado: TipoClassificado | None = None
    recibo_nota: str | None = None
    erro: str | None = None


@dataclass
class RelatorioImportacao:
    origem: Path
    cofre: Path
    storage: Path
    ambiente: str
    total_encontrados: int = 0
    importados: int = 0
    ja_importados: int = 0
    simulados: int = 0
    erros: int = 0
    custo_ia_usd: float = 0.0
    itens: list[ItemImportado] = field(default_factory=list)

    def em_markdown(self) -> str:
        linhas = [
            f"# Relatório de importação — {self.origem.name}",
            "",
            f"- **Origem:** `{self.origem}`",
            f"- **Cofre:** `{self.cofre}` (ambiente `{self.ambiente}`)",
            f"- **Storage:** `{self.storage}`",
            f"- **Encontrados:** {self.total_encontrados}",
            f"- **Importados agora:** {self.importados}",
            f"- **Já importados (ignorados):** {self.ja_importados}",
            f"- **Simulados (dry-run):** {self.simulados}",
            f"- **Erros:** {self.erros}",
        ]
        if self.custo_ia_usd > 0:
            linhas.append(f"- **Custo estimado de IA:** USD {self.custo_ia_usd:.6f}")
        linhas.extend(["", "## Itens", ""])
        for item in self.itens:
            partes = [f"`{item.relativo_origem}`", f"status: **{item.status}**"]
            if item.ficha_fonte:
                partes.append(f"ficha: `{item.ficha_fonte}`")
            if item.nota_classificada:
                partes.append(f"destino: `{item.nota_classificada}` ({item.tipo_classificado})")
            if item.erro:
                partes.append(f"erro: {item.erro}")
            linhas.append("- " + " | ".join(partes))
        return "\n".join(linhas) + "\n"


def _abrir_pasta(caminho: Path, *, criar: bool = False) -> int:
    """Abre todos os componentes desde `/`, sem seguir atalhos em nenhum nível."""
    absoluto = Path(os.path.abspath(caminho))
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for parte in absoluto.parts[1:]:
            if criar:
                with contextlib.suppress(FileExistsError):
                    os.mkdir(parte, mode=0o700, dir_fd=fd)
            proximo = os.open(parte, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = proximo
        return fd
    except BaseException:
        os.close(fd)
        raise


def _abrir_fonte(caminho: Path) -> int:
    pasta = _abrir_pasta(caminho.parent)
    try:
        fd = os.open(caminho.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=pasta)
    finally:
        os.close(pasta)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("A origem precisa ser arquivo regular, sem atalho")
    return fd


def _sha256_arquivo(fd: int) -> str:
    h = hashlib.sha256()
    posicao = 0
    while bloco := os.pread(fd, 65_536, posicao):
        h.update(bloco)
        posicao += len(bloco)
    return h.hexdigest()


def _slug_base(titulo: str, *, repeticao: int = 0) -> str:
    return nome_do_titulo(titulo, repeticao=repeticao, pasta=True)


def _limpar_titulo(nome_sem_ext: str) -> str:
    limpo = re.sub(r"[\x00-\x1f\x7f\x85\u2028\u2029]+", " ", nome_sem_ext)
    limpo = re.sub(r"[_]+", " ", limpo)
    limpo = " ".join(limpo.split()).strip()
    return limpo[:120] or "Documento importado"


def _extrair_docx(caminho: Path) -> TextoExtraido:
    try:
        with zipfile.ZipFile(caminho) as arquivo_zip:
            xml_bytes = arquivo_zip.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError, OSError) as exc:
        return TextoExtraido("", metodo="docx", observacao=f"DOCX ilegível: {exc}")

    try:
        raiz = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        return TextoExtraido("", metodo="docx", observacao=f"XML de DOCX inválido: {exc}")

    ns_w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragrafos: list[str] = []
    for paragrafo in raiz.iter(f"{ns_w}p"):
        pedacos = [t.text for t in paragrafo.iter(f"{ns_w}t") if t.text]
        linha = "".join(pedacos).strip()
        if linha:
            paragrafos.append(linha)
    texto = "\n\n".join(paragrafos)[:LIMITE_TEXTO_EXTRAIDO]
    return TextoExtraido(texto, metodo="docx")


def _extrair_pdf_pymupdf(caminho: Path) -> TextoExtraido | None:
    try:
        import pymupdf  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        doc = pymupdf.open(caminho)
        total = len(doc)
        limite = min(total, MAX_PAGINAS_PDF)
        paginas: list[str] = []
        for idx in range(limite):
            txt = str(doc[idx].get_text("text")).strip()
            if txt:
                paginas.append(txt)
        doc.close()
        texto = "\n\n".join(paginas)[:LIMITE_TEXTO_EXTRAIDO]
        obs = "" if texto else "PDF sem camada de texto digital legível."
        return TextoExtraido(texto, paginas=total, metodo="pymupdf", observacao=obs)
    except Exception as exc:
        return TextoExtraido("", metodo="pymupdf", observacao=f"Erro ao ler PDF: {exc}")


def _desescapar_literal_pdf(bruto: bytes) -> str:
    saida = bytearray()
    i = 0
    n = len(bruto)
    while i < n:
        ch = bruto[i]
        if ch == 92 and i + 1 < n:  # backslash
            prox = bruto[i + 1]
            mapa = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
            if prox in mapa:
                saida.append(mapa[prox])
                i += 2
                continue
            if prox in (40, 41, 92):  # (, ), \
                saida.append(prox)
                i += 2
                continue
        saida.append(ch)
        i += 1
    return saida.decode("latin-1", errors="replace").strip()


def _extrair_pdf_basico(caminho: Path) -> TextoExtraido:
    """Extração local sem dependências externas para PDFs simples com texto embutido."""
    try:
        bruto = caminho.read_bytes()
    except OSError as exc:
        return TextoExtraido("", metodo="pdf-basico", observacao=f"Erro ao ler PDF: {exc}")

    paginas = len(re.findall(rb"/Type\s*/Page\b", bruto))
    blocos: list[bytes] = [bruto]
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", bruto, flags=re.S):
        conteudo = m.group(1)
        try:
            blocos.append(zlib.decompress(conteudo))
        except zlib.error:
            blocos.append(conteudo)

    trechos: list[str] = []
    vistos: set[str] = set()
    for bloco in blocos:
        for m in re.finditer(rb"\(((?:\\.|[^\\()])+)\)\s*Tj", bloco):
            texto = _desescapar_literal_pdf(m.group(1))
            if texto and texto not in vistos:
                vistos.add(texto)
                trechos.append(texto)

    texto_final = "\n".join(trechos)[:LIMITE_TEXTO_EXTRAIDO]
    obs = "" if texto_final else "PDF sem camada de texto digital legível (OCR sob demanda)."
    return TextoExtraido(
        texto_final,
        paginas=paginas or None,
        metodo="pdf-basico",
        observacao=obs,
    )


def extrair_texto(
    caminho: Path,
    pasta_origem: Path | None = None,
    *,
    nome_logico: Path | None = None,
    tamanho_bytes: int | None = None,
) -> TextoExtraido:
    """Extrai texto ou metadados estruturais de um arquivo sem alterá-lo."""
    logico = nome_logico or caminho
    ext = logico.suffix.lower()
    if ext in EXTENSOES_TEXTO:
        conteudo = caminho.read_text(encoding="utf-8", errors="replace")
        return TextoExtraido(conteudo[:LIMITE_TEXTO_EXTRAIDO], metodo="texto")
    if ext == ".docx":
        return _extrair_docx(caminho)
    if ext == ".pdf":
        via_mupdf = _extrair_pdf_pymupdf(caminho)
        if via_mupdf is not None:
            return via_mupdf
        return _extrair_pdf_basico(caminho)
    if ext in EXTENSOES_VIDEO:
        meta = indexar_video_por_contexto(logico, pasta_origem, tamanho_bytes=tamanho_bytes)
        linhas = [
            f"- **Coleção:** {meta['colecao']}",
            f"- **Domínio:** {meta['dominio']}",
            f"- **Tamanho:** {meta['tamanho_mb']} MB",
        ]
        if meta["volume"] is not None:
            linhas.append(f"- **Volume/Aula:** {meta['volume']}")
        return TextoExtraido("", metodo="video-contexto", observacao="\n".join(linhas))
    if ext in EXTENSOES_IMAGEM:
        return TextoExtraido(
            "",
            metodo="imagem",
            observacao=f"Imagem ({ext}) copiada para o storage.",
        )
    if ext in EXTENSOES_AUDIO:
        return TextoExtraido(
            "",
            metodo="audio",
            observacao=f"Áudio ({ext}) copiado para o storage.",
        )
    return TextoExtraido(
        "",
        metodo="metadados",
        observacao=f"Arquivo de referência ({ext}) copiado para o storage.",
    )


def indexar_video_por_contexto(
    caminho_video: Path,
    pasta_origem: Path | None = None,
    *,
    tamanho_bytes: int | None = None,
) -> dict[str, Any]:
    """Indexação estrutural de vídeo a custo zero (portada da v1)."""
    if pasta_origem and caminho_video.is_relative_to(pasta_origem):
        partes_relativas = list(caminho_video.relative_to(pasta_origem).parts)
    else:
        partes_relativas = list(caminho_video.parts[-3:])

    partes_str = " ".join(p.lower() for p in caminho_video.parts)
    if "xadrez" in partes_str or "chess" in partes_str:
        dominio = "xadrez"
    elif "culinaria" in partes_str or "receita" in partes_str or "gastronomia" in partes_str:
        dominio = "culinaria"
    elif "programacao" in partes_str or "codigo" in partes_str or "dev" in partes_str:
        dominio = "computacao"
    else:
        dominio = "geral"

    colecao = partes_relativas[0] if len(partes_relativas) >= 2 else "avulso"
    titulo = caminho_video.stem
    match_vol = re.search(r"(?:vol|volume|aula|capitulo|\b)(\d+)\b", titulo, re.IGNORECASE)
    volume = int(match_vol.group(1)) if match_vol else None
    tamanho_mb = round(
        (tamanho_bytes if tamanho_bytes is not None else caminho_video.stat().st_size)
        / (1024 * 1024),
        2,
    )

    return {
        "dominio": dominio,
        "colecao": colecao,
        "titulo": titulo,
        "volume": volume,
        "tamanho_mb": tamanho_mb,
        "extensao": caminho_video.suffix.lower(),
    }


def classificar_heuristica(titulo: str, texto: str) -> TipoClassificado:
    """Classifica um documento em `projeto`, `area` ou `nota` sem chamar IA."""
    combinado = f"{titulo}\n{texto}".lower()
    sem_acentos = (
        combinado.replace("á", "a")
        .replace("à", "a")
        .replace("â", "a")
        .replace("ã", "a")
        .replace("é", "e")
        .replace("ê", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ô", "o")
        .replace("õ", "o")
        .replace("ú", "u")
        .replace("ç", "c")
    )
    tem_data_tarefa = bool(re.search(r"-\s*\[[ xX]\].*(?:\d{4}-\d{2}-\d{2}|📅)", texto))
    pontos_projeto = sum(1 for p in _PALAVRAS_PROJETO if re.search(rf"\b{p}\b", sem_acentos))
    pontos_area = sum(1 for p in _PALAVRAS_AREA if re.search(rf"\b{p}\b", sem_acentos))
    if tem_data_tarefa or (pontos_projeto >= 2 and pontos_projeto >= pontos_area):
        return "projeto"
    if pontos_area >= 2 and pontos_area > pontos_projeto:
        return "area"
    return "nota"


def classificar_com_ia(
    titulo: str,
    texto: str,
    provedor_guardado: ProvedorGuardado,
) -> tuple[TipoClassificado, str]:
    """Classifica com IA sob `ProvedorGuardado`; cai para heurística em erro ou teto."""
    amostra = texto[:2000]
    mensagens = [
        {
            "role": "system",
            "content": (
                "Classifique o documento em exatamente um tipo: nota, projeto ou area. "
                'Responda apenas JSON: {"tipo": "nota"|"projeto"|"area", "resumo": "frase curta"}.'
            ),
        },
        {
            "role": "user",
            "content": f"Título: {titulo}\n\nTrecho:\n{amostra}",
        },
    ]
    pedacos: list[str] = []
    try:
        for evento in provedor_guardado.conversar(
            mensagens, [], escolha="none", max_tokens=200, tempo_limite=30.0
        ):
            if isinstance(evento, Texto):
                pedacos.append(evento.delta)
    except (ErroProvedor, TetoEstourado):
        return classificar_heuristica(titulo, texto), ""

    resposta = "".join(pedacos).strip()
    try:
        m = re.search(r"\{.*\}", resposta, flags=re.S)
        dados = json.loads(m.group(0) if m else resposta)
        tipo_bruto = str(dados.get("tipo", "")).strip().lower()
        resumo = str(dados.get("resumo", "")).strip()
        if tipo_bruto in ("nota", "projeto", "area"):
            return tipo_bruto, resumo  # type: ignore[return-value]
    except (ValueError, TypeError, AttributeError):
        pass
    return classificar_heuristica(titulo, texto), ""


def _montar_previa(texto: str) -> str:
    linhas = [
        linha.strip() for linha in texto.splitlines() if linha.strip() and not linha.startswith("#")
    ][:LIMITE_PREVIA_LINHAS]
    if not linhas:
        return ""
    return "\n".join(f"> {linha[:240]}" for linha in linhas)


def _renderizar_ficha_fonte(
    *,
    titulo: str,
    ambiente: str,
    criado_iso: str,
    relativo_origem: str,
    sha256: str,
    tamanho_bytes: int,
    nome_storage: str | None,
    caminho_storage: Path | None,
    extraido: TextoExtraido,
    resumo_ia: str = "",
) -> bytes:
    """Gera a ficha em `fontes/` compatível com `Modo.IA` (5 campos + bloco humano vazio)."""
    detalhes = [
        f"- **Origem relativa:** `{relativo_origem}`",
        f"- **SHA-256:** `{sha256}`",
        f"- **Tamanho:** {tamanho_bytes} bytes",
        f"- **Extração:** `{extraido.metodo}`",
    ]
    if extraido.paginas is not None:
        detalhes.append(f"- **Páginas:** {extraido.paginas}")
    if nome_storage and caminho_storage is not None:
        link_storage = f"[abrir arquivo]({caminho_storage.as_uri()})"
        detalhes.append(f"- **Storage:** `{nome_storage}` ({link_storage})")

    bloco_ia: list[str] = ["### Metadados da fonte", *detalhes]
    if resumo_ia:
        bloco_ia.extend(["", "### Síntese", resumo_ia])
    if extraido.observacao:
        bloco_ia.extend(["", "### Observações", extraido.observacao])
    previa = _montar_previa(extraido.texto)
    if previa:
        bloco_ia.extend(["", "### Prévia do conteúdo", previa])

    texto = (
        "---\n"
        "tipo: fonte\n"
        f"ambiente: {ambiente}\n"
        "autor: ia\n"
        f'criado: "{criado_iso}"\n'
        "origem: importacao\n"
        "---\n\n"
        f"# {titulo}\n\n"
        "## Nas minhas palavras\n\n"
        "## Complemento da IA\n\n" + "\n".join(bloco_ia) + "\n"
    )
    return texto.encode("utf-8")


def _renderizar_nota_classificada(
    *,
    tipo: TipoClassificado,
    titulo: str,
    ambiente: str,
    autor: str,
    criado_iso: str,
    ficha_rel: str,
    texto_original: str,
    resumo_ia: str = "",
) -> bytes:
    """Gera nota, projeto ou área preservando o texto humano e ligando à ficha de fonte."""
    voz = texto_original.strip() or "*(vazio)*"
    link_fonte = wikilink(ficha_rel, titulo)
    complemento = [f"- **Fonte importada:** {link_fonte}"]
    if resumo_ia:
        complemento.append(f"- **Síntese:** {resumo_ia}")
    extra_acoes = (
        "\n## Próximas ações\n\n- [ ] Revisar material importado\n"
        if tipo in ("projeto", "area")
        else ""
    )
    texto = (
        "---\n"
        f"tipo: {tipo}\n"
        f"ambiente: {ambiente}\n"
        f"autor: {autor}\n"
        f'criado: "{criado_iso}"\n'
        "origem: importacao\n"
        "---\n\n"
        f"# {titulo}\n\n"
        "## Nas minhas palavras\n\n"
        f"{voz}\n\n"
        "## Complemento da IA\n\n" + "\n".join(complemento) + "\n" + extra_acoes
    )
    return texto.encode("utf-8")


def _carregar_manifesto(caminho: Path) -> dict[str, dict[str, Any]]:
    if not caminho.exists():
        return {}
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        if isinstance(dados, dict) and isinstance(dados.get("itens"), dict):
            return dict(dados["itens"])
    except (OSError, ValueError):
        pass
    return {}


def _salvar_manifesto(caminho: Path, origem: Path, itens: dict[str, dict[str, Any]]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    carga = {
        "versao": 1,
        "origem": str(origem),
        "atualizado_em": datetime.now(UTC).isoformat(),
        "itens": itens,
    }
    temporario = caminho.with_suffix(".tmp")
    temporario.write_text(json.dumps(carga, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporario.replace(caminho)


def _listar_arquivos(origem: Path) -> list[Path]:
    if origem.is_file():
        return [origem] if origem.suffix.lower() in EXTENSOES_SUPORTADAS else []
    pasta = _abrir_pasta(origem)
    os.close(pasta)
    encontrados: list[Path] = []
    for raiz, dirs, arquivos in os.walk(origem):
        if any((Path(raiz) / nome).is_symlink() for nome in dirs):
            raise ValueError("A origem contém pasta que é atalho")
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for nome in sorted(arquivos):
            if nome.startswith("."):
                continue
            caminho = Path(raiz) / nome
            if caminho.suffix.lower() in EXTENSOES_SUPORTADAS:
                encontrados.append(caminho)
    return encontrados


def _copiar_para_storage(
    fonte_fd: int,
    arquivo: Path,
    storage: Path,
    slug_base: str,
    sha256: str,
) -> tuple[str, Path, bool]:
    """Copia para `storage` com nome ASCII. Devolve `(nome, destino, ja_existia_igual)`."""
    pasta_fd = _abrir_pasta(storage, criar=True)
    try:
        ext = arquivo.suffix.lower()
        for repeticao in range(1000):
            slug = _slug_base(slug_base, repeticao=repeticao)
            nome = f"{slug}{ext}"
            destino = storage / nome
            try:
                saida_fd = os.open(
                    nome,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o600,
                    dir_fd=pasta_fd,
                )
            except FileExistsError:
                try:
                    existente_fd = os.open(
                        nome, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=pasta_fd
                    )
                except FileNotFoundError:
                    continue  # outro processo removeu a colisão: tente novo nome
                try:
                    if not stat.S_ISREG(os.fstat(existente_fd).st_mode):
                        raise ValueError("Destino não é arquivo regular")
                    if _sha256_arquivo(existente_fd) == sha256:
                        return nome, destino, True
                finally:
                    os.close(existente_fd)
                continue
            criado = os.fstat(saida_fd)
            try:
                digest = hashlib.sha256()
                posicao = 0
                with os.fdopen(saida_fd, "wb") as saida:
                    while bloco := os.pread(fonte_fd, 65_536, posicao):
                        saida.write(bloco)
                        digest.update(bloco)
                        posicao += len(bloco)
                    origem_info = os.fstat(fonte_fd)
                    os.utime(saida.fileno(), ns=(origem_info.st_atime_ns, origem_info.st_mtime_ns))
                    saida.flush()
                    os.fsync(saida.fileno())
                if digest.hexdigest() != sha256:
                    raise OSError("A origem mudou durante a importação")
                return nome, destino, False
            except BaseException:
                try:
                    atual = os.stat(nome, dir_fd=pasta_fd, follow_symlinks=False)
                    if (atual.st_dev, atual.st_ino) == (criado.st_dev, criado.st_ino):
                        os.unlink(nome, dir_fd=pasta_fd)
                except FileNotFoundError:
                    pass
                raise
    finally:
        os.close(pasta_fd)
    raise FileExistsError(f"Sem nome disponível no storage para {arquivo.name}")


def _escolher_caminho_livre(
    cofre: Cofre,
    pasta_rel: str,
    titulo: str,
    *,
    sha256_esperado: str | None = None,
) -> tuple[str, str, bool]:
    """Escolhe `<pasta_rel>/<slug>.md` livre; se já existe com o mesmo SHA-256, sinaliza."""
    for repeticao in range(1000):
        nome = nome_do_titulo(titulo, repeticao=repeticao)
        rel = f"{pasta_rel}/{nome}"
        atual = cofre.conteudo_atual(rel)
        if atual is None:
            return rel, nome.removesuffix(".md"), False
        if sha256_esperado and sha256_esperado.encode("ascii") in atual:
            return rel, nome.removesuffix(".md"), True
    raise FileExistsError(f"Sem nome disponível em {pasta_rel} para {titulo}")


def importar_pasta(
    origem: Path,
    cofre_dir: Path,
    *,
    ambiente: str,
    autor: str | None = None,
    storage_dir: Path | None = None,
    estado_dir: Path | None = None,
    manifesto_path: Path | None = None,
    classificar: bool = False,
    dry_run: bool = False,
    limite: int | None = None,
    provedor: Provedor | None = None,
    tetos: Tetos | None = None,
    modelo: str = Configuracao.modelo,
) -> RelatorioImportacao:
    """Importa todos os documentos suportados de `origem` para `cofre_dir`."""
    origem_real = Path(os.path.abspath(origem))
    if not origem_real.exists():
        raise FileNotFoundError(f"Origem não encontrada: {origem_real}")
    origem_fd = _abrir_pasta(origem_real) if origem_real.is_dir() else _abrir_fonte(origem_real)
    os.close(origem_fd)
    cofre_real = Path(os.path.abspath(cofre_dir))
    cofre_fd = _abrir_pasta(cofre_real)
    os.close(cofre_fd)
    storage_real = Path(
        os.path.abspath(storage_dir or (cofre_real.parent / f"{cofre_real.name}-storage"))
    )
    estado_real = (estado_dir or (cofre_real.parent / f".{cofre_real.name}-estado")).resolve()
    slug_origem = _slug_base(origem_real.name)
    manifesto_real = (
        manifesto_path.resolve()
        if manifesto_path is not None
        else (estado_real / f"importacao-manifesto-{slug_origem}.json")
    )

    quem = autor or (ambiente if ambiente != "compartilhado" else "usuario")
    arquivos = _listar_arquivos(origem_real)
    relatorio = RelatorioImportacao(
        origem=origem_real,
        cofre=cofre_real,
        storage=storage_real,
        ambiente=ambiente,
        total_encontrados=len(arquivos),
    )

    manifesto = _carregar_manifesto(manifesto_real)
    escritor = Escritor(cofre_real, estado_real)
    nucleo = escritor.nucleo()

    provedor_guardado: ProvedorGuardado | None = None
    controle: Controle | None = None
    if classificar and provedor is not None and not dry_run:
        preco = PRECOS_PADRAO.get(modelo, PRECO_DESCONHECIDO)
        orcamento = Orcamento(estado_real, lambda: date.today())
        controle = Controle(tetos or Tetos(), preco, orcamento)
        provedor_guardado = ProvedorGuardado(provedor, controle)

    processados_novos = 0
    for arquivo in arquivos:
        relativo = arquivo.name if origem_real.is_file() else str(arquivo.relative_to(origem_real))
        fonte_fd: int | None = None
        try:
            fonte_fd = _abrir_fonte(arquivo)
            sha256 = _sha256_arquivo(fonte_fd)
            registrado = manifesto.get(relativo)
            if (
                registrado
                and registrado.get("sha256") == sha256
                and registrado.get("ficha_fonte")
                and nucleo.conteudo_atual(str(registrado["ficha_fonte"])) is not None
                and (
                    not classificar
                    or not registrado.get("nota_classificada")
                    or nucleo.conteudo_atual(str(registrado["nota_classificada"])) is not None
                )
            ):
                relatorio.ja_importados += 1
                relatorio.itens.append(
                    ItemImportado(
                        relativo_origem=relativo,
                        status="ja_importado",
                        slug=str(registrado.get("slug", "")),
                        arquivo_storage=registrado.get("arquivo_storage"),
                        ficha_fonte=registrado.get("ficha_fonte"),
                        nota_classificada=registrado.get("nota_classificada"),
                        tipo_classificado=registrado.get("tipo_classificado"),
                    )
                )
                continue

            if limite is not None and processados_novos >= limite:
                break

            titulo = _limpar_titulo(arquivo.stem)
            slug_inicial = _slug_base(titulo)

            if dry_run:
                relatorio.simulados += 1
                relatorio.itens.append(
                    ItemImportado(
                        relativo_origem=relativo,
                        status="dry_run",
                        slug=slug_inicial,
                        ficha_fonte=f"fontes/{slug_inicial}.md",
                    )
                )
                continue

            extraido = extrair_texto(
                Path(f"/proc/self/fd/{fonte_fd}"),
                origem_real if origem_real.is_dir() else None,
                nome_logico=arquivo,
                tamanho_bytes=os.fstat(fonte_fd).st_size,
            )
            nome_storage, destino_storage, _ = _copiar_para_storage(
                fonte_fd, arquivo, storage_real, slug_inicial, sha256
            )

            ficha_rel, slug_ficha, ficha_ja_existe = _escolher_caminho_livre(
                nucleo, "fontes", titulo, sha256_esperado=sha256
            )
            if ficha_ja_existe:
                relatorio.ja_importados += 1
                manifesto[relativo] = {
                    "sha256": sha256,
                    "slug": slug_ficha,
                    "arquivo_storage": str(destino_storage),
                    "ficha_fonte": ficha_rel,
                }
                _salvar_manifesto(manifesto_real, origem_real, manifesto)
                relatorio.itens.append(
                    ItemImportado(
                        relativo_origem=relativo,
                        status="ja_importado",
                        slug=slug_ficha,
                        arquivo_storage=str(destino_storage),
                        ficha_fonte=ficha_rel,
                    )
                )
                continue

            tipo_classificado: TipoClassificado | None = None
            resumo_ia = ""
            if classificar:
                if provedor_guardado is not None:
                    tipo_classificado, resumo_ia = classificar_com_ia(
                        titulo, extraido.texto, provedor_guardado
                    )
                else:
                    tipo_classificado = classificar_heuristica(titulo, extraido.texto)

            criado_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M")
            bytes_ficha = _renderizar_ficha_fonte(
                titulo=titulo,
                ambiente=ambiente,
                criado_iso=criado_iso,
                relativo_origem=relativo,
                sha256=sha256,
                tamanho_bytes=os.fstat(fonte_fd).st_size,
                nome_storage=nome_storage,
                caminho_storage=destino_storage,
                extraido=extraido,
                resumo_ia=resumo_ia,
            )
            proposta_id = nucleo.propor(ficha_rel, bytes_ficha, pediu_por=quem)
            recibo_ficha = nucleo.aprovar(proposta_id, aprovador=quem)

            nota_rel: str | None = None
            recibo_nota: str | None = None
            if classificar and tipo_classificado is not None:
                pasta_destino = f"{ambiente}/{PASTA_POR_TIPO[tipo_classificado]}"
                nota_rel, _, _ = _escolher_caminho_livre(nucleo, pasta_destino, titulo)
                bytes_nota = _renderizar_nota_classificada(
                    tipo=tipo_classificado,
                    titulo=titulo,
                    ambiente=ambiente,
                    autor=quem,
                    criado_iso=criado_iso,
                    ficha_rel=ficha_rel,
                    texto_original=extraido.texto,
                    resumo_ia=resumo_ia,
                )
                recibo_nota = nucleo.criar_como_pessoa(
                    nota_rel,
                    bytes_nota,
                    autoria_pessoa(quem),
                    ambiente=ambiente,
                    canal="importacao",
                )

            manifesto[relativo] = {
                "sha256": sha256,
                "slug": slug_ficha,
                "arquivo_storage": str(destino_storage),
                "ficha_fonte": ficha_rel,
                "recibo_ficha": recibo_ficha,
                "nota_classificada": nota_rel,
                "tipo_classificado": tipo_classificado,
                "recibo_nota": recibo_nota,
            }
            _salvar_manifesto(manifesto_real, origem_real, manifesto)

            processados_novos += 1
            relatorio.importados += 1
            relatorio.itens.append(
                ItemImportado(
                    relativo_origem=relativo,
                    status="importado",
                    slug=slug_ficha,
                    arquivo_storage=str(destino_storage),
                    ficha_fonte=ficha_rel,
                    recibo_ficha=recibo_ficha,
                    nota_classificada=nota_rel,
                    tipo_classificado=tipo_classificado,
                    recibo_nota=recibo_nota,
                )
            )
        except Exception as exc:
            relatorio.erros += 1
            relatorio.itens.append(
                ItemImportado(relativo_origem=relativo, status="erro", erro=str(exc))
            )
        finally:
            if fonte_fd is not None:
                os.close(fonte_fd)

    if controle is not None:
        relatorio.custo_ia_usd = controle.custo
    return relatorio


def _criar_provedor_cli(
    arquivo_chave: Path | None,
    cofre: Path,
    modelo: str,
) -> Provedor | None:
    if arquivo_chave is None:
        return None
    chave = ler_chave(arquivo_chave, cofre)
    return ProvedorOpenAI(Configuracao(modelo=modelo), TransporteHttp(chave))


def principal(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Importa documentos de uma pasta de origem para um cofre Karu v2."
    )
    parser.add_argument("origem", type=Path, help="Pasta ou arquivo de origem (somente leitura).")
    parser.add_argument("--cofre", type=Path, required=True, help="Caminho do cofre Karu v2.")
    parser.add_argument(
        "--ambiente", required=True, help="Ambiente de destino (ex.: usuario1, compartilhado)."
    )
    parser.add_argument(
        "--autor", default=None, help="Identificador de quem importa (padrão: o ambiente)."
    )
    parser.add_argument(
        "--storage",
        type=Path,
        default=None,
        help="Pasta de storage plano para cópias binárias (padrão: ao lado do cofre).",
    )
    parser.add_argument(
        "--estado",
        type=Path,
        default=None,
        help="Pasta de estado local para manifesto, máquina e orçamento.",
    )
    parser.add_argument("--manifesto", type=Path, default=None, help="Arquivo JSON de manifesto.")
    parser.add_argument(
        "--classificar",
        action="store_true",
        help="Também cria nota, projeto ou área no ambiente, ligada à ficha de fonte.",
    )
    parser.add_argument(
        "--chave-ia",
        type=Path,
        default=None,
        help="Arquivo da chave da IA (0600) para classificação assistida sob teto de custo.",
    )
    parser.add_argument("--modelo", default=Configuracao.modelo, help="Modelo da IA (opcional).")
    parser.add_argument(
        "--limite", type=int, default=None, help="Processa no máximo N novos itens."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simula a importação sem copiar arquivos nem gravar no cofre.",
    )
    parser.add_argument(
        "--relatorio", type=Path, default=None, help="Salva o relatório final em Markdown."
    )
    args = parser.parse_args(argv)

    provedor = (
        _criar_provedor_cli(args.chave_ia, args.cofre, args.modelo) if args.classificar else None
    )
    relatorio = importar_pasta(
        args.origem,
        args.cofre,
        ambiente=args.ambiente,
        autor=args.autor,
        storage_dir=args.storage,
        estado_dir=args.estado,
        manifesto_path=args.manifesto,
        classificar=args.classificar,
        dry_run=args.dry_run,
        limite=args.limite,
        provedor=provedor,
        tetos=Tetos.do_ambiente(),
        modelo=args.modelo,
    )
    texto_relatorio = relatorio.em_markdown()
    if args.relatorio is not None:
        args.relatorio.parent.mkdir(parents=True, exist_ok=True)
        args.relatorio.write_text(texto_relatorio, encoding="utf-8")
    print(texto_relatorio)
    return 0 if relatorio.erros == 0 else 1


if __name__ == "__main__":
    raise SystemExit(principal())
