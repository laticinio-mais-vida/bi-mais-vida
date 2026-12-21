"""Conexão somente leitura com o banco Firebird 2.1 do ERP: a cópia no PC ou, no coletor (bi/coletor.py), o de produção.

Adaptado de Desktop\\RAG\\gdb2sql\\gdb2sql\\firebird.py:
- o fdb 2.x exige fb_shutdown/fb_shutdown_callback, que só existem no fbclient a partir
  do Firebird 2.5; devolvemos funções vazias quando a DLL 2.1 não as tem;
- conectamos com charset NONE e decodificamos o texto em cp1252 sem nunca falhar;
- todas as consultas rodam numa única transação somente leitura (snapshot).

A única gravação que o BI faz no ERP (o limite e o prazo de um cliente, a pedido de quem analisa o crédito) fica à
parte, em bi/fb_gravacao.py, com a conexão e a transação dela. Esta conexão, a de todas as leituras, continua sem
gravar.

Nada aqui escreve no ERP, e três coisas garantem isso mesmo com um erro no resto do programa:
- a transação das consultas é somente leitura (isc_tpb_read): o próprio Firebird recusa INSERT, UPDATE, DELETE e DDL;
- a transação padrão da conexão, que o fdb abriria sozinho se alguém usasse `con.cursor()`, também é somente leitura;
- consulta() só aceita SQL que começa com SELECT (SomenteLeitura para o resto), antes de mandar ao banco.
consulta() é o único caminho até o banco: é o único lugar do programa que executa SQL no Firebird, e
tests/test_coletor.py confere isso no código. No banco de produção, o mais seguro é o usuário da conexão ter só GRANT
SELECT (veja docs/publicacao_vps.md); com o SYSDBA, valem as três de cima.

Isolamento: `snapshot` (padrão) vê o banco como estava no começo, então as tabelas batem entre si; enquanto a transação
dura, o Firebird não recolhe as versões antigas dos registros. `read_committed` não segura nada, mas cada consulta vê o
que foi gravado até ela (os totais de duas tabelas podem diferir por uma venda feita no meio).
"""
from __future__ import annotations

import codecs
import ctypes
import logging
import re
import time

import fdb
from fdb import ibase

log = logging.getLogger("bi.fb")

ISOLAMENTOS = ("snapshot", "read_committed")
PARTE = 20_000  # linhas trazidas do banco de cada vez
_SELECT = re.compile(r"select\s", re.IGNORECASE)
_ESCREVE = re.compile(r"\bgen_id\s*\(|\bnext\s+value\s+for\b|\bwith\s+lock\b|\bfor\s+update\b", re.IGNORECASE)

_api_carregada = False


class SomenteLeitura(RuntimeError):
    """Pediram uma consulta que não é SELECT: nada foi mandado ao banco."""


def tpb_somente_leitura(isolamento: str = "snapshot"):
    """O bloco de parâmetros da transação: sempre de leitura, sem esperar por travas."""
    if isolamento not in ISOLAMENTOS:
        raise ValueError(f"isolamento = {isolamento!r} em [banco] no config.ini: use snapshot ou read_committed")
    tpb = fdb.TPB()
    tpb.access_mode = ibase.isc_tpb_read
    tpb.isolation_level = ((ibase.isc_tpb_read_committed, ibase.isc_tpb_rec_version) if isolamento == "read_committed"
                           else ibase.isc_tpb_concurrency)
    tpb.lock_resolution = ibase.isc_tpb_nowait
    return tpb


def conferir_select(sql: str) -> None:
    """SomenteLeitura se o SQL não for um SELECT só: comentário no começo e ponto e vírgula no meio também recusam. O
    SELECT que mexe no banco fica de fora: GEN_ID e NEXT VALUE FOR avançam um gerador mesmo numa transação somente
    leitura (e o Firebird 2.1 não tem permissão para gerador), e WITH LOCK trava os registros."""
    texto = sql.strip()
    if not _SELECT.match(texto) or ";" in texto.rstrip(";") or _ESCREVE.search(texto):
        raise SomenteLeitura(f"só SELECT é aceito no banco do ERP (recusado: {texto[:60]!r})")


def _instalar_shim_cliente_legado() -> None:
    # O fdb abre o fbclient com ctypes.WinDLL no Windows (importado na hora de carregar) e, no Linux,
    # com o CDLL que o fdb.ibase importou ao ser carregado; por isso no Linux a troca é no ibase.CDLL
    # (trocar ctypes.CDLL não chega no fdb).
    nome = "WinDLL" if hasattr(ctypes, "WinDLL") else "CDLL"
    base = getattr(ctypes, nome)

    class _LegacyDLL(base):
        _stubbed = ("fb_shutdown", "fb_shutdown_callback")

        def __getattr__(self, name):
            try:
                return super().__getattr__(name)
            except AttributeError:
                if name in self._stubbed:
                    stub = ctypes.CFUNCTYPE(ctypes.c_int)(lambda *a: 0)
                    setattr(self, name, stub)
                    return stub
                raise

    if nome == "WinDLL":
        ctypes.WinDLL = _LegacyDLL
    else:
        ibase.CDLL = _LegacyDLL


def _codec_tolerante(encoding: str) -> str:
    """Registra (uma vez) um codec que decodifica com `encoding` trocando bytes inválidos por U+FFFD."""
    base = codecs.lookup(encoding)
    nome = f"painel_{base.name}_tolerante".replace("-", "_")
    try:
        codecs.lookup(nome)
        return nome
    except LookupError:
        pass
    info = codecs.CodecInfo(
        name=nome,
        encode=lambda text, errors="strict": base.encode(text, "replace"),
        decode=lambda data, errors="replace": base.decode(data, "replace"),
    )
    codecs.register(lambda n: info if n == nome else None)
    return nome


def carregar_api(fbclient: str | None) -> None:
    """Carrega a biblioteca cliente do Firebird uma vez por processo (a de `fbclient`, ou a que o fdb achar)."""
    global _api_carregada
    if not _api_carregada:
        if fbclient:
            _instalar_shim_cliente_legado()
            fdb.load_api(fbclient)
        _api_carregada = True


class BancoSomenteLeitura:
    """Uso: `with BancoSomenteLeitura(...) as bd: linhas = bd.consulta(sql, params)`."""

    def __init__(self, arquivo: str, usuario: str, senha: str, host: str = "localhost",
                 fbclient: str | None = None, codificacao: str = "cp1252", isolamento: str = "snapshot"):
        tpb = tpb_somente_leitura(isolamento)  # antes de conectar: um isolamento errado não chega a abrir o banco
        carregar_api(fbclient)
        self.codificacao = codificacao
        self.isolamento = isolamento
        dsn = f"{host}:{arquivo}" if host else arquivo
        self.con = fdb.connect(dsn=dsn, user=usuario, password=senha, charset="NONE", sql_dialect=3)
        self.con._python_charset = _codec_tolerante(codificacao)
        # A transação que o fdb abre sozinho (con.cursor(), con.begin()) também fica somente leitura.
        self.con.default_tpb = tpb
        self.con.main_transaction.default_tpb = tpb
        self.tr = self.con.trans(default_tpb=tpb)
        self.cur = self.tr.cursor()

    def consulta(self, sql: str, params=()) -> list[tuple]:
        conferir_select(sql)
        t0 = time.perf_counter()
        self.cur.execute(sql, params)
        linhas: list[tuple] = []
        while True:  # em partes: com fetchall, o resultado inteiro ficava duas vezes na memória (cru e tratado)
            parte = self.cur.fetchmany(PARTE)
            if not parte:
                break
            linhas.extend(tuple(self._texto(v) for v in linha) for linha in parte)
        if log.isEnabledFor(logging.DEBUG):  # a medição do coletor (bi/coletor.py medir) liga
            log.debug("%.2f s, %d linhas: %s", time.perf_counter() - t0, len(linhas), " ".join(sql.split())[:90])
        return linhas

    def _texto(self, v):
        if isinstance(v, bytes):
            v = v.decode(self.codificacao, errors="replace")
        return v.strip() if isinstance(v, str) else v

    def fechar(self) -> None:
        for passo in (self.cur.close, self.tr.commit, self.con.close):
            try:
                passo()
            except Exception:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fechar()
