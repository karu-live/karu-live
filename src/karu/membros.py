"""Pessoas e ambientes como configuração do cofre (`_karu/karu.yaml`).

O código não conhece nenhuma pessoa: tudo vem do arquivo. Há dois tipos de ambiente, o individual
de cada pessoa e o `compartilhado` (implícito: nasce com duas ou mais pessoas e nunca é apagado).
Sem limite de pessoas.

Garantias:
- `adicionar_pessoa` cria a pasta do ambiente e grava o yaml de forma atômica;
- `retirar_pessoa` só mexe no yaml: **nunca apaga nem move notas**. A pasta fica e passa a ser um
  ambiente *arquivado*;
- `conferir_cofre` só acusa divergências; nunca corrige nada.

Caminhos: toda operação abre o cofre por descritor, componente a componente, com `O_NOFOLLOW`
(do `/` até a raiz do cofre e daí até cada pasta e arquivo). Um symlink em **qualquer** componente
é recusado, e nada é escrito fora da raiz recebida. Não há janela entre "conferir" e "escrever":
a escrita usa o descritor já aberto.
"""

from __future__ import annotations

import contextlib
import errno
import json
import os
import re
import stat
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import yaml

from karu.nomes import nome_do_titulo

VERSAO_FORMATO = 1
DIRETORIO_CONFIG = "_karu"
ARQUIVO_CONFIG = "karu.yaml"
COMPARTILHADO = "compartilhado"
# Nomes que nunca podem ser ambiente de pessoa: o compartilhado e as pastas da raiz do cofre.
RESERVADOS = frozenset({COMPARTILHADO, "inbox", "fontes"})
SUBPASTAS = ("notas", "projetos", "areas")
PASTAS_RAIZ = ("fontes", "inbox")
TAREFAS_PESSOA = nome_do_titulo("Tarefas")
TAREFAS_COMUNS = nome_do_titulo("Tarefas comuns")
# Compras são do ambiente compartilhado e não dependem de quem pediu: um arquivo só, com a
# seção "Compras". Cada linha diz quem pediu e por onde (veja `texto_de_compra`).
ARQUIVO_COMPRAS = nome_do_titulo("Compras")
SECAO_COMPRAS = "Compras"
_CANAIS_DE_PEDIDO = {
    "telegram": "Telegram",
    "telegram_audio": "Telegram (áudio)",
    "portal": "Portal",
    "portal_chat": "conversa do Portal",
}
_PADRAO_NOME = re.compile(r"[a-z0-9][a-z0-9-]*")
_CHAVES_PESSOA = {"id", "ambiente", "nome"}

Estado = Literal["pessoa", "compartilhado", "arquivado"]


class ErroMembros(ValueError):
    """Configuração inválida ou operação recusada. A mensagem diz o que corrigir."""


class AmbienteNegado(ValueError):
    """O ambiente não existe (`nao_existe`) ou está arquivado (somente leitura)."""

    def __init__(self, mensagem: str, *, nao_existe: bool) -> None:
        super().__init__(mensagem)
        self.nao_existe = nao_existe


@dataclass(frozen=True)
class Pessoa:
    id: str
    ambiente: str
    nome: str


@dataclass(frozen=True)
class Ambiente:
    nome: str
    estado: Estado
    pessoa: Pessoa | None = None


@dataclass(frozen=True)
class Divergencia:
    """Uma nota cujo campo `ambiente` não bate com a pasta ou com a configuração."""

    caminho: str  # relativo à raiz do cofre
    motivo: Literal[
        "sem_ambiente",
        "ambiente_invalido",
        "frontmatter_invalido",
        "pasta_diferente",
        "fora_da_configuracao",
        "ilegivel",
        "link_simbolico",
    ]
    declarado: str | None
    esperado: str | None


def caminho_config(cofre: Path) -> Path:
    return cofre / DIRETORIO_CONFIG / ARQUIVO_CONFIG


# --------------------------------------------------------------------------- descritores

_ABRIR_PASTA = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _e_link(fd: int, nome: str) -> bool:
    try:
        return stat.S_ISLNK(os.stat(nome, dir_fd=fd, follow_symlinks=False).st_mode)
    except OSError:
        return False


def _abrir_subpasta(fd: int, nome: str, *, criar: bool = False) -> int | None:
    """Abre `nome` dentro de `fd` sem seguir symlink. None se não existe (e `criar` é falso)."""
    if criar:
        with contextlib.suppress(FileExistsError):
            os.mkdir(nome, dir_fd=fd)
    try:
        return os.open(nome, _ABRIR_PASTA, dir_fd=fd)
    except FileNotFoundError:
        return None
    except OSError as erro:
        if erro.errno in (errno.ELOOP, errno.ENOTDIR):
            motivo = "é um link simbólico" if _e_link(fd, nome) else "não é uma pasta"
            raise ErroMembros(f"recusado: {nome!r} {motivo}; o cofre não segue links.") from erro
        raise


@contextlib.contextmanager
def _abrir_cofre(cofre: Path, *, criar: bool = False) -> Iterator[int]:
    """Descritor da raiz do cofre, aberto do `/` para baixo sem seguir nenhum symlink."""
    absoluto = Path(os.path.abspath(cofre))
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for componente in absoluto.parts[1:]:
            proximo = _abrir_subpasta(fd, componente, criar=criar)
            if proximo is None:
                raise ErroMembros(f"o cofre não existe: {componente!r} não foi encontrado.")
            os.close(fd)
            fd = proximo
        yield fd
    finally:
        os.close(fd)


def _ler_arquivo(fd: int, nome: str) -> bytes | None:
    """Conteúdo de um arquivo regular, sem seguir symlink; None se não existe."""
    try:
        numero = os.open(nome, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except FileNotFoundError:
        return None
    except OSError as erro:
        if erro.errno == errno.ELOOP:
            raise ErroMembros(f"recusado: {nome!r} é um link simbólico.") from erro
        raise
    with os.fdopen(numero, "rb") as arquivo:
        if not stat.S_ISREG(os.fstat(arquivo.fileno()).st_mode):
            raise ErroMembros(f"recusado: {nome!r} não é um arquivo regular.")
        return arquivo.read()


# --------------------------------------------------------------------------- validação


def validar_nome_ambiente(nome: object) -> str:
    """Só minúsculas, dígitos e hífen (não começa com hífen); fora os nomes reservados."""
    if nome == DIRETORIO_CONFIG:
        raise ErroMembros(
            f"o nome {nome!r} é reservado para a configuração do Karu; escolha outro."
        )
    if not isinstance(nome, str) or not _PADRAO_NOME.fullmatch(nome):
        raise ErroMembros(
            f"nome de ambiente inválido: {nome!r}. Use só letras minúsculas, dígitos e hífen, "
            "sem começar por hífen."
        )
    if nome in RESERVADOS:
        raise ErroMembros(f"o nome de ambiente {nome!r} é reservado; escolha outro.")
    return nome


def _validar_pessoa(id_: object, ambiente: object, nome: object, onde: str) -> Pessoa:
    """Validação completa de uma pessoa. Toda entrada (yaml, API pública) passa por aqui."""
    if not isinstance(id_, str) or not _PADRAO_NOME.fullmatch(id_):
        raise ErroMembros(f"{onde}: id inválido {id_!r} (minúsculas, dígitos e hífen).")
    validar_nome_ambiente(ambiente)
    if not isinstance(nome, str) or not nome.strip():
        raise ErroMembros(f"{onde}: o nome de exibição precisa ser um texto não vazio.")
    return Pessoa(id=id_, ambiente=str(ambiente), nome=nome.strip())


def _pessoa_de(item: Any, posicao: int) -> Pessoa:
    onde = f"pessoa #{posicao}"
    if not isinstance(item, dict):
        raise ErroMembros(f"{onde}: esperado um bloco com id, ambiente e nome.")
    faltam = _CHAVES_PESSOA - set(item)
    sobram = set(item) - _CHAVES_PESSOA
    if faltam:
        raise ErroMembros(f"{onde}: faltam os campos {sorted(faltam)}.")
    if sobram:
        raise ErroMembros(f"{onde}: campos desconhecidos {sorted(map(str, sobram))}.")
    return _validar_pessoa(item["id"], item["ambiente"], item["nome"], onde)


def _validar_pessoas(pessoas: list[Pessoa]) -> list[Pessoa]:
    """Valida cada pessoa (campos) e o conjunto (não vazio, sem repetição). Devolve normalizadas."""
    if not pessoas:
        raise ErroMembros("a configuração precisa de pelo menos uma pessoa.")
    normalizadas = [
        _validar_pessoa(p.id, p.ambiente, p.nome, f"pessoa #{i}") for i, p in enumerate(pessoas, 1)
    ]
    ids: set[str] = set()
    ambientes: set[str] = set()
    for p in normalizadas:
        if p.id in ids:
            raise ErroMembros(f"id repetido: {p.id!r}.")
        if p.ambiente in ambientes:
            raise ErroMembros(f"ambiente repetido: {p.ambiente!r}.")
        ids.add(p.id)
        ambientes.add(p.ambiente)
    return normalizadas


def validar_site(valor: object) -> str | None:
    """URL pública opcional; nunca aceita código, credenciais ou controles."""
    if valor is None:
        return None
    if not isinstance(valor, str) or any(
        c.isspace() or ord(c) <= 32 or ord(c) == 127 or c == "\\" for c in valor
    ):
        raise ErroMembros("site precisa ser uma URL http ou https válida.")
    try:
        partes = urlsplit(valor)
        valido = (
            partes.scheme in ("http", "https")
            and bool(partes.hostname)
            and partes.username is None
            and partes.password is None
        )
        _ = partes.port  # também recusa portas malformadas
    except ValueError:
        valido = False
    if not valido:
        raise ErroMembros("site precisa ser uma URL http ou https válida.")
    return valor


def ler_site(cofre: Path) -> str | None:
    """Lê o site opcional pelos mesmos descritores seguros da configuração."""
    with _abrir_cofre(cofre) as raiz:
        return validar_site(_ler_config_fd(raiz).get("site"))


def _nome_compartilhado(dados: dict[str, Any]) -> str:
    nome = dados.get("compartilhado", COMPARTILHADO)
    return COMPARTILHADO if nome == COMPARTILHADO else validar_nome_ambiente(nome)


def _ler_config_fd(raiz: int) -> dict[str, Any]:
    pasta = _abrir_subpasta(raiz, DIRETORIO_CONFIG)
    bruto: bytes | None = None
    if pasta is not None:
        try:
            bruto = _ler_arquivo(pasta, ARQUIVO_CONFIG)
        finally:
            os.close(pasta)
    if bruto is None:
        raise ErroMembros(f"configuração ausente: {DIRETORIO_CONFIG}/{ARQUIVO_CONFIG}.")
    try:
        dados = yaml.safe_load(bruto.decode("utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as erro:
        raise ErroMembros(f"{DIRETORIO_CONFIG}/{ARQUIVO_CONFIG} não é um yaml válido.") from erro
    if not isinstance(dados, dict):
        raise ErroMembros("formato inválido: esperado um bloco com 'versao' e 'pessoas'.")
    versao = dados.get("versao")
    if type(versao) is not int or versao != VERSAO_FORMATO:
        raise ErroMembros(
            f"versão do formato não suportada: {versao!r} (esperado o inteiro {VERSAO_FORMATO})."
        )
    extras = set(dados) - {"versao", "pessoas", "site", "compartilhado", "dono"}
    if extras:
        raise ErroMembros(f"campos desconhecidos na raiz: {sorted(map(str, extras))}.")
    validar_site(dados.get("site"))
    dono = dados.get("dono")
    if "dono" in dados and (not isinstance(dono, str) or not _PADRAO_NOME.fullmatch(dono)):
        raise ErroMembros("dono precisa ser um id de pessoa válido.")
    _nome_compartilhado(dados)
    return dados


def _ler_pessoas_fd(raiz: int, dados: dict[str, Any] | None = None) -> list[Pessoa]:
    if dados is None:
        dados = _ler_config_fd(raiz)
    lista = dados.get("pessoas")
    if lista is None:
        lista = []
    if not isinstance(lista, list):
        raise ErroMembros("formato inválido: 'pessoas' precisa ser uma lista.")
    pessoas = [_pessoa_de(item, i) for i, item in enumerate(lista, start=1)]
    _validar_pessoas(pessoas)
    compartilhado = _nome_compartilhado(dados)
    if any(p.ambiente == compartilhado for p in pessoas):
        raise ErroMembros("O ambiente compartilhado não pode pertencer a uma pessoa.")
    for p in pessoas:
        ambiente = _abrir_subpasta(raiz, p.ambiente)
        if ambiente is None:
            raise ErroMembros(
                f"a pasta do ambiente {p.ambiente!r} (pessoa {p.id!r}) não existe no cofre."
            )
        os.close(ambiente)
    return pessoas


def ler_pessoas(cofre: Path) -> list[Pessoa]:
    """Lê e valida `_karu/karu.yaml`. Levanta `ErroMembros` com mensagem clara."""
    with _abrir_cofre(cofre) as raiz:
        return _ler_pessoas_fd(raiz)


def ler_dono(cofre: Path) -> str | None:
    """Id da pessoa ativa indicada explicitamente como dona no YAML do cofre."""
    with _abrir_cofre(cofre) as raiz:
        dados = _ler_config_fd(raiz)
        dono = dados.get("dono")
        if dono is None:
            return None
        return next((p.id for p in _ler_pessoas_fd(raiz, dados) if p.id == dono), None)


# --------------------------------------------------------------------------- escrita


def _gravar_fd(raiz: int, pessoas: list[Pessoa]) -> None:
    """Grava o yaml de forma atômica, pelo descritor: temporário exclusivo na mesma pasta +
    `fsync` + `os.replace`. Nada é publicado se a validação falhar."""
    pessoas = _validar_pessoas(pessoas)
    extras = {}
    existente = _abrir_subpasta(raiz, DIRETORIO_CONFIG)
    if existente is not None:
        try:
            if _ler_arquivo(existente, ARQUIVO_CONFIG) is not None:
                dados = _ler_config_fd(raiz)
                extras = {
                    chave: dados[chave]
                    for chave in ("site", "compartilhado", "dono")
                    if dados.get(chave) is not None
                }
        finally:
            os.close(existente)
    texto = yaml.safe_dump(
        {
            "versao": VERSAO_FORMATO,
            **extras,
            "pessoas": [{"id": p.id, "ambiente": p.ambiente, "nome": p.nome} for p in pessoas],
        },
        allow_unicode=True,
        sort_keys=False,
    )
    pasta = _abrir_subpasta(raiz, DIRETORIO_CONFIG, criar=True)
    if pasta is None:
        raise ErroMembros("A pasta não pôde ser criada.")
    temporario = f".{ARQUIVO_CONFIG}.{uuid.uuid4().hex}.tmp"
    try:
        try:
            numero = os.open(
                temporario,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=pasta,
            )
            with os.fdopen(numero, "w", encoding="utf-8") as saida:
                saida.write(texto)
                saida.flush()
                os.fsync(saida.fileno())
            os.replace(temporario, ARQUIVO_CONFIG, src_dir_fd=pasta, dst_dir_fd=pasta)
            os.fsync(pasta)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(temporario, dir_fd=pasta)
    finally:
        os.close(pasta)


def citar_metadata(texto: str) -> str:
    """Escalar YAML entre aspas, escapando quebras Unicode para impedir dobramento pelo YAML."""
    return (
        json.dumps(texto, ensure_ascii=False)
        .replace("\u0085", r"\u0085")
        .replace("\u2028", r"\u2028")
        .replace("\u2029", r"\u2029")
    )


def texto_de_compra(texto: str, quem: str, canal: str) -> str:
    """Item de compra com a origem do pedido: quem pediu e por onde. Idempotente."""
    limpo = " ".join(texto.split())
    if "(pedido por " in limpo:
        return limpo
    return f"{limpo} (pedido por {quem}, via {_CANAIS_DE_PEDIDO.get(canal, canal)})"


def nome_arquivo_tarefas(ambiente: str) -> str:
    """Nome do arquivo de tarefas avulsas do ambiente: o único lugar onde o nome é decidido."""
    return TAREFAS_COMUNS if ambiente == COMPARTILHADO else TAREFAS_PESSOA


def texto_tarefas(ambiente: str, origem: str = "karu-init") -> bytes:
    """Arquivo de tarefas avulsas, sem nenhuma tarefa. Segue o formato do núcleo: cinco campos,
    `autor: ia` e valores plain só na gramática simples (por isso `criado` vai entre aspas)."""
    comuns = ambiente == COMPARTILHADO
    criado = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M")
    titulo = "Tarefas comuns" if comuns else "Tarefas"
    orientacao = (
        "É aqui que ficam as tarefas avulsas de todas as pessoas. Eu anoto, vocês riscam. 🦜"
        if comuns
        else "É aqui que ficam as tarefas avulsas. Eu anoto, você risca. 🦜"
    )
    texto = (
        f"---\ntipo: tarefas_avulsas\nambiente: {citar_metadata(ambiente)}\nautor: ia\n"
        f'criado: "{criado}"\norigem: {citar_metadata(origem)}\n---\n\n# {titulo}\n\n{orientacao}\n'
    )
    return texto.encode("utf-8")


def _criar_tarefas_fd(pasta: int, ambiente: str) -> None:
    """Criação exclusiva: se o arquivo já existe (ou é um link), fica intocado."""
    nome = nome_arquivo_tarefas(ambiente)
    try:
        numero = os.open(
            nome, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=pasta
        )
    except FileExistsError:
        return
    with os.fdopen(numero, "wb") as saida:
        saida.write(texto_tarefas(ambiente))
        saida.flush()
        os.fsync(saida.fileno())


def _criar_pastas_fd(raiz: int, ambiente: str) -> None:
    """Estrutura de um ambiente: `notas`, `projetos`, `areas` e o arquivo de tarefas. Só cria o
    que falta; nada existente é tocado."""
    pasta = _abrir_subpasta(raiz, ambiente, criar=True)
    if pasta is None:
        raise ErroMembros("A pasta não pôde ser criada.")
    try:
        for sub in SUBPASTAS:
            filha = _abrir_subpasta(pasta, nome_do_titulo(sub, pasta=True), criar=True)
            if filha is None:
                raise ErroMembros("A subpasta do ambiente não pôde ser criada.")
            os.close(filha)
        _criar_tarefas_fd(pasta, ambiente)
    finally:
        os.close(pasta)


def _criar_estrutura_fd(raiz: int, pessoas: list[Pessoa]) -> None:
    """Pastas da raiz, ambiente de cada pessoa e, com duas ou mais pessoas, o compartilhado."""
    for nome in PASTAS_RAIZ:
        _fechar(_abrir_subpasta(raiz, nome, criar=True))
    for p in pessoas:
        _criar_pastas_fd(raiz, p.ambiente)
    if len(pessoas) >= 2:
        _criar_pastas_fd(raiz, COMPARTILHADO)


def criar_configuracao(cofre: Path, pessoas: list[Pessoa]) -> None:
    """Cria a configuração de um cofre novo, com as pastas das pessoas (e o compartilhado, só com
    duas ou mais). Valida tudo antes de criar qualquer pasta ou arquivo."""
    pessoas = _validar_pessoas(pessoas)
    with _abrir_cofre(cofre, criar=True) as raiz:
        pasta = _abrir_subpasta(raiz, DIRETORIO_CONFIG)
        if pasta is not None:
            try:
                if _ler_arquivo(pasta, ARQUIVO_CONFIG) is not None:
                    raise ErroMembros("o cofre já tem configuração; use adicionar_pessoa.")
            finally:
                os.close(pasta)
        _criar_estrutura_fd(raiz, pessoas)
        _gravar_fd(raiz, pessoas)


def _fechar(fd: int | None) -> None:
    if fd is not None:
        os.close(fd)


def adicionar_pessoa(cofre: Path, ambiente: str, nome: str, id: str | None = None) -> Pessoa:
    """Inclui uma pessoa. Se a pasta do ambiente já existe (ambiente arquivado), reativa-a sem
    tocar nas notas; faltando subpastas, só as cria."""
    nova = _validar_pessoa(ambiente if id is None else id, ambiente, nome, "nova pessoa")
    with _abrir_cofre(cofre) as raiz:
        dados = _ler_config_fd(raiz)
        pessoas = _ler_pessoas_fd(raiz, dados)
        compartilhado = _nome_compartilhado(dados)
        if nova.ambiente == compartilhado:
            raise ErroMembros("O ambiente compartilhado não pode pertencer a uma pessoa.")
        todas = [*pessoas, nova]
        _validar_pessoas(todas)  # id ou ambiente repetido
        _criar_pastas_fd(raiz, nova.ambiente)
        if len(todas) >= 2:  # de 1 para 2 pessoas nasce o compartilhado
            _criar_pastas_fd(raiz, compartilhado)
        _gravar_fd(raiz, todas)
    return nova


def retirar_pessoa(cofre: Path, id: str) -> Pessoa:
    """Tira a pessoa da configuração. Nunca apaga nem move nada: a pasta vira ambiente arquivado."""
    with _abrir_cofre(cofre) as raiz:
        pessoas = _ler_pessoas_fd(raiz)
        alvo = next((p for p in pessoas if p.id == id), None)
        if alvo is None:
            raise ErroMembros(f"não há pessoa com id {id!r}.")
        if len(pessoas) == 1:
            raise ErroMembros(
                "não dá para retirar a última pessoa: o cofre precisa de uma, no mínimo."
            )
        _gravar_fd(raiz, [p for p in pessoas if p.id != id])
    return alvo


# --------------------------------------------------------------------------- consulta


def _pastas_arquivadas(raiz: int, ativos: set[str]) -> list[str]:
    """Pastas da raiz com nome válido de ambiente que não estão na configuração. Link simbólico
    não é ambiente."""
    nomes: list[str] = []
    with os.scandir(raiz) as entradas:
        for e in sorted(entradas, key=lambda x: x.name):
            if not e.is_dir(follow_symlinks=False) or e.name in PASTAS_RAIZ or e.name in ativos:
                continue
            if _PADRAO_NOME.fullmatch(e.name):  # ignora `_karu`, `.git`, `_sistema`...
                nomes.append(e.name)
    return nomes


def _ambientes_fd(raiz: int) -> list[Ambiente]:
    dados = _ler_config_fd(raiz)
    pessoas = _ler_pessoas_fd(raiz, dados)
    ativos = {p.ambiente for p in pessoas}
    nome_compartilhado = _nome_compartilhado(dados)
    # O padrão continua valendo em cofres antigos. Uma configuração explícita também
    # autoriza o ambiente em cofres de uma pessoa.
    compartilhado = (
        "compartilhado" in dados or len(pessoas) >= 2 or _existe_pasta(raiz, nome_compartilhado)
    )
    if compartilhado:
        ativos.add(nome_compartilhado)
    return [
        *(Ambiente(p.ambiente, "pessoa", p) for p in pessoas),
        *([Ambiente(nome_compartilhado, "compartilhado")] if compartilhado else []),
        *(Ambiente(n, "arquivado") for n in _pastas_arquivadas(raiz, ativos)),
    ]


def _existe_pasta(raiz: int, nome: str) -> bool:
    try:
        return stat.S_ISDIR(os.stat(nome, dir_fd=raiz, follow_symlinks=False).st_mode)
    except OSError:
        return False


def ambientes(cofre: Path) -> list[Ambiente]:
    """Todos os ambientes: as pessoas (na ordem do yaml), o compartilhado e os arquivados."""
    with _abrir_cofre(cofre) as raiz:
        return _ambientes_fd(raiz)


def _frontmatter(texto: str) -> object:
    """O bloco entre `---` como yaml seguro. None se não há frontmatter; levanta YAMLError."""
    m = re.match(r"---\r?\n(.*?)\r?\n---(?:\r?\n|$)", texto, re.S)
    if not m:
        return None
    return yaml.safe_load(m.group(1))


def _classificar(texto: str, rel: str, esperado: str | None, todos: set[str]) -> Divergencia | None:
    try:
        bloco = _frontmatter(texto)
    except yaml.YAMLError:
        return Divergencia(rel, "frontmatter_invalido", None, esperado)
    if not isinstance(bloco, dict):
        return Divergencia(
            rel, "frontmatter_invalido" if bloco is not None else "sem_ambiente", None, esperado
        )
    if "ambiente" not in bloco:
        return Divergencia(rel, "sem_ambiente", None, esperado)
    declarado = bloco["ambiente"]
    if not isinstance(declarado, str) or not declarado.strip():
        return Divergencia(rel, "ambiente_invalido", None, esperado)
    if esperado is not None and declarado != esperado:
        return Divergencia(rel, "pasta_diferente", declarado, esperado)
    if declarado not in todos:
        return Divergencia(rel, "fora_da_configuracao", declarado, esperado)
    return None


def _percorrer(
    fd: int, prefixo: str, esperado: str | None, todos: set[str], achadas: list[Divergencia]
) -> None:
    """Percorre a árvore por descritor, sem seguir symlink. Só lê."""
    with os.scandir(fd) as entradas:
        lista = sorted(entradas, key=lambda x: x.name)
    for e in lista:
        rel = f"{prefixo}/{e.name}"
        if e.is_symlink():
            achadas.append(Divergencia(rel, "link_simbolico", None, esperado))
        elif e.is_dir(follow_symlinks=False):
            filha = _abrir_subpasta(fd, e.name)
            if filha is not None:
                try:
                    _percorrer(filha, rel, esperado, todos, achadas)
                finally:
                    os.close(filha)
        elif e.name.endswith(".md"):
            try:
                bruto = _ler_arquivo(fd, e.name)
                texto = (bruto or b"").decode("utf-8")
            except (OSError, UnicodeDecodeError, ErroMembros):
                achadas.append(Divergencia(rel, "ilegivel", None, esperado))
                continue
            d = _classificar(texto, rel, esperado, todos)
            if d is not None:
                achadas.append(d)


def conferir_cofre(cofre: Path) -> list[Divergencia]:
    """Acusa notas cujo `ambiente` não bate com a pasta ou com a configuração. Só lê, por
    descritor e sem seguir symlink (um link dentro do cofre é acusado, não lido)."""
    achadas: list[Divergencia] = []
    with _abrir_cofre(cofre) as raiz:
        estados = {a.nome: a.estado for a in _ambientes_fd(raiz)}
        todos = set(estados)
        with os.scandir(raiz) as entradas:
            topo = sorted(entradas, key=lambda x: x.name)
        for e in topo:
            e_ambiente = e.name in todos
            arquivado = estados.get(e.name) == "arquivado"
            if not (e_ambiente or e.name in RESERVADOS):
                continue  # `_karu`, `.git` etc.
            if e.is_symlink():
                achadas.append(Divergencia(e.name, "link_simbolico", None, None))
                continue
            if not e.is_dir(follow_symlinks=False):
                continue
            pasta = _abrir_subpasta(raiz, e.name)
            if pasta is None:
                continue
            try:
                if arquivado:
                    # Ambiente arquivado é histórico: a nota guarda o ambiente de origem (não o da
                    # pasta) e pode nem ter frontmatter. Só vale acusar o que sai da configuração.
                    historicas: list[Divergencia] = []
                    _percorrer(pasta, e.name, None, todos, historicas)
                    achadas.extend(d for d in historicas if d.motivo != "sem_ambiente")
                else:
                    _percorrer(pasta, e.name, e.name if e_ambiente else None, todos, achadas)
            finally:
                os.close(pasta)
    return achadas


def exigir_ambiente_editavel(cofre: Path, ambiente: str) -> None:
    """Regra comum da porta de escrita e da aprovação de propostas de vínculos."""
    with _abrir_cofre(cofre) as raiz:
        estados = {a.nome: a.estado for a in _ambientes_fd(raiz)}
    if ambiente not in estados:
        raise AmbienteNegado("Ambiente não encontrado.", nao_existe=True)
    if estados[ambiente] == "arquivado":
        raise AmbienteNegado("Ambiente arquivado: só leitura.", nao_existe=False)
