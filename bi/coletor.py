"""Coletor: lê o banco do ERP de produção e manda o cache ao site, sem o painel e sem a cópia do banco.

Para que serve: o painel do PC (app.py) só manda dados novos quando alguém traz a cópia do banco e deixa a janela aberta.
O coletor roda numa máquina da rede do servidor do ERP (um contêiner Docker; deploy/coletor), conecta no Firebird de
produção e faz o mesmo trabalho sozinho, nos horários de [coletor] no config.ini dele.

O que ele reaproveita, sem mudar: a extração (bi/cache.py Cache.atualizar), a conexão somente leitura (bi/fb.py) e o
envio ao site (bi/publicacao.py Envio: o mesmo pacote, a mesma chave, a mesma assinatura, a mesma rota). O site não sabe
se o pacote veio do PC ou do coletor.

Só lê. Duas coisas valem para qualquer usuário do Firebird: a transação é somente leitura (o próprio banco recusa
INSERT, UPDATE, DELETE e criação de tabela nela) e a conexão só manda SELECT (bi/fb.py recusa o resto antes de chegar
ao banco). Todo o SQL que vai ao ERP está escrito neste repositório, em bi/cache.py (a extração) e aqui (o teste de
conexão e a medição); nada vem de fora, e tests/test_coletor.py confere um por um. Uma terceira trava depende do
usuário: com um usuário só de leitura (GRANT SELECT nas tabelas da extração; --permissoes mostra como criar), o banco
recusa a gravação também pela permissão. Em 15/12/2026 o usuário e o TI decidiram usar o SYSDBA, que pode tudo: nesse
caso valem as duas primeiras, e o teste de conexão avisa.

Como roda: em "batidas". A cada minuto o laço confere se há o que fazer e, se houver, chama uma batida num processo à
parte: ela extrai (se chegou um horário da agenda), envia (se o site ainda não tem o cache de agora) e sai. Assim a
memória da extração é devolvida no fim, uma batida travada é encerrada no tempo máximo (o Firebird desfaz a transação
quando a conexão cai) e parar o contêiner encerra tudo na hora. Nada fica conectado ao banco entre uma extração e outra:
quando o TI para o banco para atualizar o ERP, o coletor só anota a falha e tenta de novo mais tarde.

A agenda:
- horarios = 06:30, 12:30, 19:00 (os horários do dia), ou intervalo_min = 120 com entre = 07:00-19:00 (de 2 em 2 horas
  dentro da faixa); dias = seg-sab; tempo_maximo_min = 20.
- Cada horário marcado é atendido uma vez. Se o coletor estava parado na hora, atende o último horário perdido assim
  que voltar (uma vez só). Na primeira vez que roda, espera o próximo horário: quem quer na hora usa --agora.
- Extração que falha: nova tentativa em 10, 20, 40 e depois a cada 60 minutos. Envio que falha: 2, 4, 8, 16 e depois a
  cada 30 minutos, como no painel do PC.

Onde guarda: dados/coletor_estado.json (o horário já atendido, o cache que o site já tem e as falhas), dados/coletor.lock
(uma batida por vez) e logs/coletor.log (5 MB por arquivo, 5 arquivos).

Histórico da carteira: sem PostgreSQL, segue no próprio cache (bi/carteira.py CarteiraNoCache).
Planilhas de metas: o coletor não manda; o site fica com as que tem.
"""
from __future__ import annotations

import configparser
import contextlib
import datetime as dt
import json
import logging
import logging.handlers
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path

log = logging.getLogger("bi.coletor")

MODO = "coletor"
DIAS = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "sáb": 5, "dom": 6}
NOMES_DIAS = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")
INTERVALO_MINIMO = 15  # minutos: menos que isso é erro de digitação, e o banco é o de produção
ESPERAS_EXTRACAO = (10, 20, 40, 60)  # minutos até a nova tentativa, depois de cada falha seguida
FOLGA_DO_LACO = 60  # segundos além do tempo máximo antes de o laço encerrar a batida à força
TOLERANCIA_RELOGIO = 15 * 60  # a do site (bi/publicacao.py): diferença maior e ele recusa o pacote
# Saídas de uma batida.
FEITO, FALHA_EXTRACAO, FALHA_ENVIO, OCUPADO, TEMPO_ESGOTADO = 0, 1, 2, 4, 3


class ConfigInvalida(ValueError):
    """O config.ini do coletor tem um valor que não dá para usar (a mensagem diz qual e como corrigir)."""


# --- agenda ----------------------------------------------------------------------------------------------------------
def _hora(texto: str, onde: str) -> dt.time:
    try:
        h, m = texto.strip().split(":")
        return dt.time(int(h), int(m))
    except ValueError:
        raise ConfigInvalida(f"{onde} = {texto.strip()!r} no config.ini: escreva a hora como 06:30") from None


def _dias(texto: str) -> frozenset[int]:
    texto = texto.strip().lower()
    if texto in ("", "todos"):
        return frozenset(range(7))
    dias: set[int] = set()
    for parte in texto.split(","):
        pontas = [p.strip() for p in parte.split("-")]
        if not 1 <= len(pontas) <= 2 or any(p not in DIAS for p in pontas):
            raise ConfigInvalida(f"dias = {texto!r} em [coletor] no config.ini: use seg, ter, qua, qui, sex, sab e dom, "
                                 "separados por vírgula ou em faixa (seg-sab), ou todos")
        d, ate = DIAS[pontas[0]], DIAS[pontas[-1]]
        while True:  # a faixa pode passar pelo domingo (sab-seg)
            dias.add(d)
            if d == ate:
                break
            d = (d + 1) % 7
    return frozenset(dias)


@dataclass(frozen=True)
class Agenda:
    """Quando o coletor lê o ERP (seção [coletor] do config.ini)."""
    horarios: tuple[dt.time, ...] = ()
    intervalo: int | None = None  # minutos; com ele, os horários do dia saem de `entre`
    entre: tuple[dt.time, dt.time] = (dt.time(0, 0), dt.time(23, 59))
    dias: frozenset[int] = frozenset(range(7))  # 0 = segunda
    tempo_maximo: int = 20  # minutos de uma batida

    @classmethod
    def do_ini(cls, ini: configparser.ConfigParser) -> "Agenda":
        g = lambda k, d="": ini.get("coletor", k, fallback=d).strip()  # noqa: E731
        horarios, intervalo = g("horarios"), g("intervalo_min")
        if bool(horarios) == bool(intervalo):
            raise ConfigInvalida("em [coletor] no config.ini, preencha horarios (ex.: 06:30, 12:30, 19:00) ou "
                                 "intervalo_min (ex.: 120), um dos dois")
        try:
            tempo_maximo = int(g("tempo_maximo_min", "20"))
            minutos = int(intervalo) if intervalo else None
        except ValueError:
            raise ConfigInvalida("intervalo_min e tempo_maximo_min em [coletor] no config.ini são números de "
                                 "minutos") from None
        if not 5 <= tempo_maximo <= 120:
            raise ConfigInvalida(f"tempo_maximo_min = {tempo_maximo} em [coletor] no config.ini: use de 5 a 120")
        if minutos is not None and minutos < INTERVALO_MINIMO:
            raise ConfigInvalida(f"intervalo_min = {minutos} em [coletor] no config.ini: o mínimo é "
                                 f"{INTERVALO_MINIMO} (o banco é o de produção)")
        entre = cls.entre
        if g("entre"):
            pontas = g("entre").split("-")
            if len(pontas) != 2:
                raise ConfigInvalida(f"entre = {g('entre')!r} em [coletor] no config.ini: escreva como 07:00-19:00")
            entre = (_hora(pontas[0], "entre"), _hora(pontas[1], "entre"))
            if entre[0] > entre[1]:
                raise ConfigInvalida(f"entre = {g('entre')!r} em [coletor] no config.ini: o começo vem antes do fim")
        return cls(horarios=tuple(sorted(_hora(h, "horarios") for h in horarios.split(","))) if horarios else (),
                   intervalo=minutos, entre=entre, dias=_dias(g("dias", "todos")), tempo_maximo=tempo_maximo)

    def _do_dia(self, dia: dt.date) -> list[dt.datetime]:
        if dia.weekday() not in self.dias:
            return []
        if not self.intervalo:
            return [dt.datetime.combine(dia, h) for h in self.horarios]
        momentos, m, fim = [], dt.datetime.combine(dia, self.entre[0]), dt.datetime.combine(dia, self.entre[1])
        while m <= fim:
            momentos.append(m)
            m += dt.timedelta(minutes=self.intervalo)
        return momentos

    def marco(self, agora: dt.datetime) -> dt.datetime | None:
        """O horário marcado mais recente que já chegou (None: nenhum nos últimos 7 dias)."""
        for atras in range(8):
            passados = [m for m in self._do_dia(agora.date() - dt.timedelta(days=atras)) if m <= agora]
            if passados:
                return max(passados)
        return None

    def proximo(self, agora: dt.datetime) -> dt.datetime | None:
        """O próximo horário marcado depois de agora (para o log e o teste de conexão)."""
        for adiante in range(8):
            futuros = [m for m in self._do_dia(agora.date() + dt.timedelta(days=adiante)) if m > agora]
            if futuros:
                return min(futuros)
        return None

    def descricao(self) -> str:
        dias = "todos os dias" if len(self.dias) == 7 else ", ".join(NOMES_DIAS[d] for d in sorted(self.dias))
        if self.intervalo:
            return f"a cada {self.intervalo} min, das {self.entre[0]:%H:%M} às {self.entre[1]:%H:%M} ({dias})"
        return f"às {', '.join(f'{h:%H:%M}' for h in self.horarios)} ({dias})"


def _momento(texto: str | None) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(texto) if texto else None
    except ValueError:
        return None


def hora_de_extrair(agenda: Agenda, estado: dict, agora: dt.datetime) -> bool:
    """Chegou um horário marcado que ainda não foi atendido, e não está na espera de uma falha."""
    marco, atendido, espera = agenda.marco(agora), _momento(estado.get("atendido")), _momento(estado.get("extracao_proxima"))
    return marco is not None and (atendido is None or atendido < marco) and (espera is None or agora >= espera)


def hora_de_enviar(estado: dict, agora: dt.datetime) -> bool:
    """O cache de agora ainda não está no site, e não está na espera de uma falha."""
    espera = _momento(estado.get("envio_proxima"))
    return bool(estado.get("cache")) and estado.get("cache") != estado.get("enviado") and (espera is None or agora >= espera)


def ha_o_que_fazer(agenda: Agenda, estado: dict, agora: dt.datetime) -> bool:
    return hora_de_extrair(agenda, estado, agora) or hora_de_enviar(estado, agora)


# --- configuração, estado e trava ------------------------------------------------------------------------------------
def ler_config(arquivo: Path) -> configparser.ConfigParser:
    """O config.ini do coletor. Sem interpolação: uma senha com % vale como está escrita."""
    if not arquivo.is_file():
        raise ConfigInvalida(f"não achei o config.ini do coletor em {arquivo}: copie o config.modelo.ini e preencha")
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(arquivo, encoding="utf-8")
    return ini


def conferir_config(ini: configparser.ConfigParser) -> list[str]:
    """O que impede o coletor de rodar (lista vazia = pode). Nada aqui conecta."""
    from urllib.parse import urlparse

    g = lambda s, k: ini.get(s, k, fallback="").strip()  # noqa: E731
    faltas = []
    if g("publicacao", "modo").lower() != MODO:
        faltas.append(f"[publicacao] modo = {g('publicacao', 'modo') or '(vazio)'}: este programa só roda com modo = {MODO}")
    if not g("banco", "arquivo"):
        faltas.append("[banco] arquivo: falta o caminho do banco, como o servidor do ERP o enxerga")
    if not g("banco", "host"):
        faltas.append("[banco] host: falta o endereço do servidor do ERP (o coletor conecta pela rede, porta 3050)")
    if not g("banco", "usuario") or not g("banco", "senha"):
        faltas.append("[banco] usuario e senha: falta o usuário do Firebird")
    destino = urlparse(g("publicacao", "enviar_para"))
    if destino.scheme != "https" and not (destino.scheme == "http" and destino.hostname in ("127.0.0.1", "localhost",
                                                                                           "host.docker.internal")):
        faltas.append("[publicacao] enviar_para: falta o endereço do site, começando com https://")
    if not g("publicacao", "chave"):
        faltas.append("[publicacao] chave: falta a chave de envio (a mesma do site)")
    try:
        Agenda.do_ini(ini)
    except ConfigInvalida as e:
        faltas.append(str(e))
    return faltas


class Estado:
    """dados/coletor_estado.json: o que o coletor precisa lembrar de uma batida para a outra."""

    def __init__(self, arquivo: Path):
        self.arquivo = arquivo
        try:
            self.dados = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.dados = {}

    def gravar(self) -> None:
        tmp = self.arquivo.with_name(self.arquivo.name + ".tmp")
        tmp.write_text(json.dumps(self.dados, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.arquivo)


@contextlib.contextmanager
def trava(arquivo: Path):
    """Uma batida por vez: entrega True para quem conseguiu a trava. O sistema solta sozinho se o processo morrer."""
    f = open(arquivo, "a+")
    try:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True
    finally:
        f.close()


def limpo(erro, tamanho: int = 300) -> str:
    """Uma mensagem de erro numa linha só (o fdb devolve o texto do Firebird com as quebras escritas como \\n)."""
    return " ".join(str(erro).replace("\\n", " ").split())[:tamanho]


FORMATO_LOG = "%(asctime)s %(levelname)s %(name)s: %(message)s"


class _SemRastro(logging.Formatter):
    """Para a saída (docker logs): cada evento numa linha. O rastro do erro, para quem programa, fica só no arquivo."""

    def format(self, record):
        info, texto, record.exc_info, record.exc_text = record.exc_info, record.exc_text, None, None
        try:
            return super().format(record)
        finally:
            record.exc_info, record.exc_text = info, texto


def preparar_log(pasta: Path, arquivo: bool = True) -> None:
    """Na saída (docker logs) e, nas batidas, em logs/coletor.log com rotação. O laço só escreve na saída: dois
    processos girando o mesmo arquivo se atrapalham."""
    saida = logging.StreamHandler(sys.stdout)
    saida.setFormatter(_SemRastro(FORMATO_LOG))
    saidas: list[logging.Handler] = [saida]
    if arquivo:
        (pasta / "logs").mkdir(parents=True, exist_ok=True)
        saidas.append(logging.handlers.RotatingFileHandler(pasta / "logs" / "coletor.log", maxBytes=5 * 1024 * 1024,
                                                           backupCount=5, encoding="utf-8"))
        saidas[-1].setFormatter(logging.Formatter(FORMATO_LOG))
    logging.basicConfig(level=logging.INFO, handlers=saidas, force=True)


# --- a batida --------------------------------------------------------------------------------------------------------
def _cache(ini: configparser.ConfigParser, pasta: Path):
    """O cache do coletor: lê o banco em uso e guarda o histórico da carteira nele mesmo."""
    from .cache import Cache  # só aqui: o laço e a batida sem trabalho não carregam o DuckDB nem o pandas
    from .carteira import CarteiraNoCache

    cache = Cache(ini, pasta)
    cache.ao_vivo = True
    cache.carteira = CarteiraNoCache()
    return cache


def _extrair(cache, estado: Estado, agenda: Agenda, agora: dt.datetime) -> bool:
    cache.atualizar()
    e = estado.dados
    if cache.estado["erro"]:
        e["extracao_falhas"] = e.get("extracao_falhas", 0) + 1
        espera = ESPERAS_EXTRACAO[min(e["extracao_falhas"], len(ESPERAS_EXTRACAO)) - 1]
        e["extracao_proxima"] = (agora + dt.timedelta(minutes=espera)).isoformat(timespec="seconds")
        e["erro"] = f"extração: {limpo(cache.estado['erro'], 500)}"
        log.warning("a leitura do ERP falhou (nova tentativa em %d min): %s", espera, limpo(cache.estado["erro"]))
        return False
    e.update(atendido=(agenda.marco(agora) or agora).isoformat(timespec="seconds"), extracao_falhas=0,
             extracao_proxima=None, erro=None, cache=cache.info.get("extraido_em"),
             extraido_em=cache.info.get("extraido_em"), duracao=cache.estado["duracao"],
             data_ref=cache.info.get("data_ref"), carteira_erro=cache.info.get("carteira_erro"))
    if cache.info.get("carteira_erro"):
        log.warning("o cache saiu sem atualizar o histórico da carteira: %s", cache.info["carteira_erro"])
    return True


def _enviar(ini: configparser.ConfigParser, cache, estado: Estado, agora: dt.datetime) -> bool:
    from .publicacao import Envio

    e = estado.dados
    envio = Envio(ini, cache, {})  # sem planilhas: o site fica com as que tem
    envio._falhas = e.get("envio_falhas", 0)  # a espera cresce de uma batida para a outra, como no painel do PC
    versao = cache.info.get("extraido_em")
    try:
        envio.enviar()
    except Exception as erro:
        espera = max(60, round(envio._proxima - time.time()))  # a que o Envio calculou: 2, 4, 8, 16 e 30 min
        e.update(envio_falhas=envio._falhas, erro=f"envio: {limpo(erro, 500)}",
                 envio_proxima=(agora + dt.timedelta(seconds=espera)).isoformat(timespec="seconds"))
        return False
    e.update(enviado=versao, enviado_em=dt.datetime.now().isoformat(timespec="seconds"), envio_falhas=0,
             envio_proxima=None, erro=None)
    return True


def batida(ini: configparser.ConfigParser, pasta: Path, forcar: bool = False, enviar: bool = True,
           agora: dt.datetime | None = None) -> int:
    """Uma batida: extrai se chegou a hora (ou com forcar) e envia o que o site ainda não tem. Devolve FEITO,
    FALHA_EXTRACAO, FALHA_ENVIO ou OCUPADO (outra batida em andamento)."""
    agora = agora or dt.datetime.now()
    agenda = Agenda.do_ini(ini)
    dados = pasta / "dados"
    dados.mkdir(parents=True, exist_ok=True)
    with trava(dados / "coletor.lock") as minha:
        if not minha:
            if forcar:
                log.warning("já há uma leitura do ERP em andamento; esta não começou")
            return OCUPADO
        estado = Estado(dados / "coletor_estado.json")
        e = estado.dados
        if "atendido" not in e:  # primeira vez: espera o próximo horário (quem quer na hora usa --agora)
            e["atendido"] = agora.isoformat(timespec="seconds")
            estado.gravar()
            proximo = agenda.proximo(agora)
            log.info("coletor preparado; primeira leitura do ERP %s",
                     f"em {proximo:%d/%m/%Y às %H:%M}" if proximo else "sem horário marcado nos próximos dias")
        saida, cache, extraiu = FEITO, None, False
        if forcar or hora_de_extrair(agenda, e, agora):
            # Passou do tempo máximo: sai na hora. A conexão cai e o Firebird desfaz a transação.
            relogio = threading.Timer(agenda.tempo_maximo * 60, lambda: os._exit(TEMPO_ESGOTADO))
            relogio.daemon = True
            relogio.start()
            try:
                log.info("lendo o ERP (%s)", "pedido na hora" if forcar else f"horário das {agenda.marco(agora):%H:%M}")
                cache = _cache(ini, pasta)
                extraiu = _extrair(cache, estado, agenda, agora)
                if not extraiu:
                    saida = FALHA_EXTRACAO
                elif not enviar:  # pediram sem enviar: o cache fica na pasta e nenhuma batida seguinte o manda
                    e["cache"] = e.get("enviado")
            finally:
                relogio.cancel()
            estado.gravar()
        # O que acabou de ser lido vai sempre (a hora da leitura, que identifica o cache, só tem os segundos).
        if enviar and saida == FEITO and (extraiu or hora_de_enviar(e, agora)):
            cache = cache or _cache(ini, pasta)
            if cache.pronto() and cache.info.get("extraido_em") == e.get("cache"):
                if not _enviar(ini, cache, estado, agora):
                    saida = FALHA_ENVIO
            else:  # o cache da pasta não é o que o estado diz (trocado à mão): não manda o que não extraiu
                log.warning("o cache em %s não é o da última leitura; nada foi enviado", cache.arquivo)
                e["cache"] = e.get("enviado")
            estado.gravar()
        e["batida"] = dt.datetime.now().isoformat(timespec="seconds")
        estado.gravar()
        return saida


# --- o laço (o que o contêiner roda) ---------------------------------------------------------------------------------
def _agenda_conferida(arquivo_config: Path) -> Agenda:
    ini = ler_config(arquivo_config)
    faltas = conferir_config(ini)
    if faltas:
        raise ConfigInvalida("; ".join(faltas))
    return Agenda.do_ini(ini)


def laco(arquivo_config: Path, pasta: Path, comando: list[str], pausa: float = 60.0,
         parar: threading.Event | None = None) -> int:
    """Fica no ar: a cada minuto relê o config.ini e, havendo o que fazer, chama uma batida num processo à parte
    (`comando`). Encerra a batida que passar do tempo máximo. SIGTERM (docker stop) e Ctrl+C encerram tudo na hora.
    Com o config.ini errado não sai (o contêiner ficaria reiniciando): avisa e espera a correção.
    parar: para os testes encerrarem o laço sem sinal."""
    if parar is None:
        parar = threading.Event()
        for sinal in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sinal, lambda *_: parar.set())
    ultimo_aviso, anunciado = None, False
    while not parar.is_set():
        try:
            agenda = _agenda_conferida(arquivo_config)
            agora = dt.datetime.now()
            if not anunciado:
                proximo, anunciado = agenda.proximo(agora), True
                log.info("coletor no ar: lê o ERP %s; próxima leitura %s", agenda.descricao(),
                         f"em {proximo:%d/%m às %H:%M}" if proximo else "sem horário nos próximos dias")
            estado = Estado(pasta / "dados" / "coletor_estado.json").dados
            trabalho = "atendido" not in estado or ha_o_que_fazer(agenda, estado, agora)
            ultimo_aviso = None
        except ConfigInvalida as e:
            if str(e) != ultimo_aviso:  # avisa uma vez, e de novo se o erro mudar
                log.error("coletor parado até o config.ini ser corrigido: %s", e)
                ultimo_aviso = str(e)
            trabalho = False
        if trabalho:
            processo = subprocess.Popen(comando)
            limite = time.monotonic() + agenda.tempo_maximo * 60 + FOLGA_DO_LACO
            while processo.poll() is None:
                if parar.is_set() or time.monotonic() > limite:
                    if not parar.is_set():
                        log.error("a batida passou de %d min e foi encerrada", agenda.tempo_maximo)
                    processo.kill()
                    processo.wait()
                    break
                parar.wait(1)
        parar.wait(pausa)
    log.info("coletor encerrado")
    return 0


# --- teste de conexão ------------------------------------------------------------------------------------------------
def _banco(ini: configparser.ConfigParser):
    from .fb import BancoSomenteLeitura

    b = ini["banco"]
    return BancoSomenteLeitura(b["arquivo"], b["usuario"], b["senha"], b.get("host", ""), b.get("fbclient") or None,
                               b.get("codificacao", "cp1252"), isolamento=b.get("isolamento", "snapshot").strip().lower())


def _relogio_do_site(destino: str) -> tuple[int, float | None]:
    """(código HTTP, segundos de diferença entre o relógio daqui e o do site), sem mandar nada."""
    req = urllib.request.Request(destino.rstrip("/") + "/login", method="GET",
                                 headers={"User-Agent": "BIMetasMaisVida-coletor/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            codigo, data = r.status, r.headers.get("Date")
    except urllib.error.HTTPError as e:
        codigo, data = e.code, e.headers.get("Date")
    diferenca = abs(time.time() - parsedate_to_datetime(data).timestamp()) if data else None
    return codigo, diferenca


def testar(ini: configparser.ConfigParser, pasta: Path, escrever=print) -> int:
    """Confere tudo o que a primeira extração vai precisar, de verdade: abre o banco e faz um SELECT em cada tabela.
    Não manda nada ao site e não grava nada no banco. Devolve 0 se tudo passou."""
    from .cache import TABELAS_ERP

    falhas = 0

    def ok(texto):
        escrever(f"  OK      {texto}")

    def aviso(texto):
        escrever(f"  AVISO   {texto}")

    def falhou(texto):
        nonlocal falhas
        falhas += 1
        escrever(f"  FALHOU  {texto}")

    escrever("1. Configuração")
    faltas = conferir_config(ini)
    for f in faltas:
        falhou(f)
    if faltas:
        escrever("\nCorrija o config.ini e rode o teste de novo.")
        return 1
    agenda = Agenda.do_ini(ini)
    ok(f"lê o ERP {agenda.descricao()}; tempo máximo de {agenda.tempo_maximo} min")
    for nome in ("dados", "logs"):
        try:
            (pasta / nome).mkdir(parents=True, exist_ok=True)
            teste = pasta / nome / ".teste"
            teste.write_text("x")
            teste.unlink()
            ok(f"a pasta {nome} aceita gravação")
        except OSError as e:
            falhou(f"a pasta {nome} não aceita gravação: {e}")

    escrever("2. Banco do ERP (Firebird)")
    b = ini["banco"]
    try:
        from . import fb  # noqa: F401  (carrega o fdb; só bi/fb.py fala com o Firebird)
    except Exception as e:
        falhou(f"o driver do Firebird (fdb) não carregou: {e}")
        return 1
    try:
        bd = _banco(ini)
    except Exception as e:
        falhou(f"não conectou em {b.get('host')}:{b['arquivo']} com o usuário {b['usuario']}: {limpo(e)}")
        return 1
    with bd:
        usuario, hora = bd.consulta("SELECT CURRENT_USER, CURRENT_TIMESTAMP FROM RDB$DATABASE")[0]
        ok(f"conectou como {usuario}; relógio do servidor do banco: {hora:%d/%m/%Y %H:%M:%S}")
        try:
            versao = bd.consulta("SELECT rdb$get_context('SYSTEM', 'ENGINE_VERSION') FROM RDB$DATABASE")[0][0]
            ok(f"Firebird {versao}; isolamento {bd.isolamento}")
        except Exception:
            pass
        # O próprio banco diz se a transação desta conexão é somente leitura (é ele que recusa a gravação).
        try:
            leitura = bd.consulta("SELECT MON$READ_ONLY FROM MON$TRANSACTIONS "
                                  "WHERE MON$TRANSACTION_ID = CURRENT_TRANSACTION")
            if leitura and leitura[0][0] == 1:
                ok("o banco confirma: a transação desta conexão é somente leitura (ele recusa qualquer gravação nela)")
            else:
                falhou(f"o banco NÃO vê a transação desta conexão como somente leitura ({leitura}): não ligue o coletor")
        except Exception as e:
            aviso(f"não deu para perguntar ao banco se a transação é somente leitura: {limpo(e, 160)}")
        administrador = str(usuario).upper() == "SYSDBA"
        if administrador:
            aviso("conectado como SYSDBA, o administrador do banco: a permissão não impede gravação. Quem impede é a "
                  "transação somente leitura (acima) e o programa, que só manda SELECT. O mais seguro é um usuário só "
                  "de leitura (python coletor.py --permissoes)")
        sem_acesso = []
        for tabela in TABELAS_ERP:
            try:
                # Uma linha com as colunas, e não "SELECT 1": o Firebird 2.1 só confere a permissão quando a consulta
                # lê alguma coluna (sem GRANT, "SELECT FIRST 1 1 FROM tabela" passa e a extração falha depois).
                bd.consulta(f"SELECT FIRST 1 * FROM {tabela}")
            except Exception as e:
                sem_acesso.append(tabela)
                falhou(f"{tabela}: {limpo(e, 160)}")
        if not sem_acesso:
            ok(f"leu as {len(TABELAS_ERP)} tabelas da extração")
        # O que o usuário pode além de ler (direto ou pelo PUBLIC). Só leitura do catálogo: nada é tentado. O
        # administrador pode tudo: o aviso de cima já disse.
        try:
            escrita = [] if administrador else bd.consulta(
                "SELECT p.RDB$RELATION_NAME, p.RDB$PRIVILEGE, p.RDB$USER FROM RDB$USER_PRIVILEGES p "
                "JOIN RDB$RELATIONS r ON r.RDB$RELATION_NAME = p.RDB$RELATION_NAME "
                "WHERE p.RDB$USER IN (CURRENT_USER, 'PUBLIC') AND p.RDB$PRIVILEGE IN ('I', 'U', 'D') "
                "AND COALESCE(r.RDB$SYSTEM_FLAG, 0) = 0")
            dono = 0 if administrador else bd.consulta(
                "SELECT COUNT(*) FROM RDB$RELATIONS WHERE RDB$OWNER_NAME = CURRENT_USER "
                "AND COALESCE(RDB$SYSTEM_FLAG, 0) = 0")[0][0]
            if escrita or dono:
                tabelas = sorted({t for t, _, _ in escrita})
                aviso(f"o usuário {usuario} pode gravar em {len(tabelas)} tabela(s)"
                      + (f" e é dono de {dono}" if dono else "")
                      + f" (ex.: {', '.join(tabelas[:5])}): peça ao TI para tirar; a transação somente leitura continua "
                        "impedindo a gravação")
            elif not administrador:
                ok(f"o usuário {usuario} não tem permissão de gravação em nenhuma tabela")
        except Exception as e:
            aviso(f"não deu para conferir as permissões de gravação: {limpo(e, 160)}")

    escrever("3. Histórico da carteira")
    try:
        cache = _cache(ini, pasta)
        if not cache.pronto():
            aviso("não há cache anterior em dados: a primeira extração sai sem o histórico da carteira. Copie o "
                  "cache.duckdb do PC para a pasta dados (a semente)")
        elif cache.sem_carteira:
            aviso("o cache anterior não traz o histórico da carteira: copie o cache.duckdb do PC para a pasta dados")
        else:
            dias, ultimo = cache.consulta("SELECT COUNT(*), MAX(data) FROM carteira_retratos")[0]
            ok(f"histórico da carteira com {dias} dia(s), o último em {ultimo:%d/%m/%Y}")
        if cache._con is not None:
            cache._con.close()
    except Exception as e:
        falhou(f"não deu para abrir o cache anterior: {e}")

    escrever("4. Site")
    destino = ini.get("publicacao", "enviar_para").strip()
    try:
        codigo, diferenca = _relogio_do_site(destino)
        if codigo >= 500:
            falhou(f"{destino} respondeu {codigo}")
        else:
            ok(f"{destino} respondeu ({codigo})")
        if diferenca is None:
            aviso("o site não informou a hora; não deu para comparar os relógios")
        elif diferenca > TOLERANCIA_RELOGIO:
            falhou(f"o relógio desta máquina está {diferenca / 60:.0f} min diferente do site: ele recusa acima de 15 min")
        else:
            ok(f"relógios com {diferenca:.0f} s de diferença (o site aceita até 15 min)")
    except Exception as e:
        falhou(f"sem conexão com {destino}: {getattr(e, 'reason', e)}")
    escrever("   (a chave de envio só é conferida no primeiro envio de verdade)")

    escrever(f"\n{'Tudo certo.' if not falhas else f'{falhas} item(ns) falharam.'}")
    return 1 if falhas else 0


# --- medição ---------------------------------------------------------------------------------------------------------
class _Consultas(logging.Handler):
    """Guarda o tempo de cada consulta que bi/fb.py escreve no log de depuração."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.linhas: list[tuple[float, int, str]] = []

    def emit(self, record):
        try:
            segundos, linhas, sql = record.args
            self.linhas.append((segundos, linhas, sql))
        except (TypeError, ValueError):
            pass


def _contadores(ini: configparser.ConfigParser) -> dict | None:
    """Os contadores de transação do banco (MON$DATABASE, que o Firebird 2.1 já tem), numa conexão à parte."""
    try:
        with _banco(ini) as bd:
            oit, oat, ost, proxima = bd.consulta("SELECT MON$OLDEST_TRANSACTION, MON$OLDEST_ACTIVE, MON$OLDEST_SNAPSHOT, "
                                                 "MON$NEXT_TRANSACTION FROM MON$DATABASE")[0]
        return {"mais_antiga": oit, "ativa_mais_antiga": oat, "snapshot_mais_antigo": ost, "proxima": proxima}
    except Exception as e:
        log.warning("não deu para ler os contadores de transação: %s", limpo(e, 160))
        return None


def _pico_de_memoria() -> float | None:
    """O maior uso de memória deste processo, em MB."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class Contadores(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            *[(n, ctypes.c_size_t) for n in (
                                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                                "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage",
                                "PeakPagefileUsage")]]
            c = Contadores()
            c.cb = ctypes.sizeof(c)
            processo = ctypes.windll.kernel32.GetCurrentProcess
            processo.restype = wintypes.HANDLE
            info = ctypes.windll.psapi.GetProcessMemoryInfo
            info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Contadores), wintypes.DWORD]
            if not info(processo(), ctypes.byref(c), c.cb):
                return None
            return c.PeakWorkingSetSize / 1e6
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3  # no Linux vem em KB
    except Exception:
        return None


def medir(ini: configparser.ConfigParser, pasta: Path, enviar: bool = False, escrever=print) -> int:
    """Uma extração de verdade, medida: o tempo e as linhas de cada consulta, a memória e os contadores de transação do
    banco antes e depois. O relatório vai para a tela e para logs/medicao-AAAA-MM-DD-HHMM.txt. Com enviar, manda o
    cache ao site no fim; sem, o cache novo fica na pasta e nada é enviado."""
    dados = pasta / "dados"
    dados.mkdir(parents=True, exist_ok=True)
    with trava(dados / "coletor.lock") as minha:
        if not minha:
            escrever("Já há uma leitura do ERP em andamento; a medição não começou.")
            return OCUPADO
        agenda = Agenda.do_ini(ini)
        relogio = threading.Timer(agenda.tempo_maximo * 60, lambda: os._exit(TEMPO_ESGOTADO))
        relogio.daemon = True
        relogio.start()
        antes = _contadores(ini)
        consultas, log_fb = _Consultas(), logging.getLogger("bi.fb")
        nivel, propaga = log_fb.level, log_fb.propagate
        log_fb.addHandler(consultas)
        log_fb.setLevel(logging.DEBUG)
        log_fb.propagate = False  # as consultas vão para o relatório, e não uma a uma para o log
        cache = _cache(ini, pasta)
        t0 = time.perf_counter()
        try:
            cache.atualizar()
        finally:
            log_fb.removeHandler(consultas)
            log_fb.setLevel(nivel)
            log_fb.propagate = propaga
        total = time.perf_counter() - t0
        depois = _contadores(ini)
        relogio.cancel()

        linhas = [f"Medição da extração em {dt.datetime.now():%d/%m/%Y %H:%M}",
                  f"Banco: {ini.get('banco', 'host', fallback='')}:{ini.get('banco', 'arquivo')}",
                  f"Isolamento: {ini.get('banco', 'isolamento', fallback='snapshot')}", ""]
        if cache.estado["erro"]:
            linhas.append(f"A EXTRAÇÃO FALHOU: {cache.estado['erro']}")
        no_banco = sum(s for s, _, _ in consultas.linhas)
        linhas += [f"Tempo total: {total:.1f} s (consultas no banco: {no_banco:.1f} s; o resto é montar o cache)",
                   f"Linhas lidas: {sum(n for _, n, _ in consultas.linhas):,}".replace(",", "."),
                   f"Pico de memória do coletor: {_pico_de_memoria() or 0:.0f} MB", ""]
        if antes and depois:
            linhas += ["Transações do banco (antes -> depois):",
                       *[f"  {nome:<22} {antes[chave]:>12} -> {depois[chave]:>12}" for nome, chave in (
                           ("próxima", "proxima"), ("mais antiga", "mais_antiga"),
                           ("ativa mais antiga", "ativa_mais_antiga"), ("snapshot mais antigo", "snapshot_mais_antigo"))],
                       f"  transações iniciadas no período (todo o ERP): {depois['proxima'] - antes['proxima']}", ""]
        linhas.append("Consultas, da mais demorada para a mais rápida:")
        linhas += [f"  {s:7.2f} s  {n:>9} linhas  {sql}" for s, n, sql in sorted(consultas.linhas, reverse=True)]
        texto = "\n".join(linhas)
        escrever(texto)
        (pasta / "logs").mkdir(parents=True, exist_ok=True)
        arquivo = pasta / "logs" / f"medicao-{dt.datetime.now():%Y-%m-%d-%H%M}.txt"
        arquivo.write_text(texto + "\n", encoding="utf-8")
        escrever(f"\nRelatório gravado em {arquivo}")
        if cache.estado["erro"]:
            return FALHA_EXTRACAO
        estado = Estado(dados / "coletor_estado.json")
        if enviar:
            estado.dados["cache"] = cache.info.get("extraido_em")
            ok = _enviar(ini, cache, estado, dt.datetime.now())
            estado.gravar()
            return FEITO if ok else FALHA_ENVIO
        # Sem enviar: o cache novo fica na pasta, e o estado aponta para ele como já resolvido (nenhuma batida o manda).
        estado.dados["cache"] = estado.dados.get("enviado")
        estado.gravar()
        return FEITO


# --- permissões ------------------------------------------------------------------------------------------------------
def permissoes(usuario: str = "BI_LEITURA") -> str:
    """O arquivo SQL que dá ao usuário do coletor a leitura das tabelas da extração, e só delas."""
    from .cache import TABELAS_ERP

    usuario = usuario.strip().upper() or "BI_LEITURA"
    return "\n".join([
        f"/* Leitura das tabelas que o BI usa, para o usuário {usuario} (Firebird 2.1). Só SELECT: nada de gravação.",
        "   1. Criar o usuário (uma vez), na pasta bin do Firebird do servidor:",
        f"        gsec -user SYSDBA -password SENHA_DO_SYSDBA -add {usuario} -pw SENHA_NOVA",
        "      (o Firebird 2.1 só considera os 8 primeiros caracteres da senha)",
        "   2. Rodar este arquivo no banco do ERP:",
        '        isql -user SYSDBA -password SENHA_DO_SYSDBA "localhost:CAMINHO_DO_BANCO.GDB" -i permissoes_bi_leitura.sql',
        f"   Para desfazer: trocar GRANT ... TO por REVOKE ... FROM e, no fim, gsec ... -delete {usuario} */",
        *[f"GRANT SELECT ON {tabela} TO {usuario};" for tabela in TABELAS_ERP],
        "COMMIT;", ""])


# --- entrada ---------------------------------------------------------------------------------------------------------
def main(raiz: Path, argumentos: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="coletor.py", description="Coletor do BI Mais Vida: lê o ERP e manda ao site")
    ap.add_argument("--uma-vez", action="store_true", help="uma batida só (extrai e envia se for a hora) e sai")
    ap.add_argument("--agora", action="store_true", help="lê o ERP e envia agora, fora da agenda")
    ap.add_argument("--testar", action="store_true", help="confere o banco, as permissões, o histórico e o site")
    ap.add_argument("--medir", action="store_true", help="uma extração medida (tempo de cada consulta, memória, "
                                                        "transações); só envia com --enviar")
    ap.add_argument("--enviar", action="store_true", help="com --medir: manda o cache ao site no fim")
    ap.add_argument("--sem-enviar", action="store_true", help="com --agora ou --uma-vez: extrai e não manda ao site")
    ap.add_argument("--permissoes", action="store_true", help="mostra o SQL das permissões de leitura no Firebird")
    ap.add_argument("--config", type=Path, help="o config.ini do coletor (padrão: o da pasta do programa)")
    ap.add_argument("--pasta", type=Path, help="onde ficam dados/ e logs/ (padrão: a pasta do programa)")
    args = ap.parse_args(argumentos)
    pasta = (args.pasta or raiz).resolve()
    arquivo = (args.config or raiz / "config.ini").resolve()

    if args.permissoes:
        usuario = "BI_LEITURA"
        with contextlib.suppress(ConfigInvalida):
            usuario = ler_config(arquivo).get("banco", "usuario", fallback=usuario)
        print(permissoes("BI_LEITURA" if usuario.strip().upper() == "SYSDBA" else usuario))
        return 0
    if not (args.testar or args.medir or args.uma_vez or args.agora):  # o laço: fica no ar mesmo com o config errado
        preparar_log(pasta, arquivo=False)
        comando = [sys.executable, str(raiz / "coletor.py"), "--uma-vez", "--config", str(arquivo), "--pasta", str(pasta)]
        return laco(arquivo, pasta, comando)
    try:
        ini = ler_config(arquivo)
        if args.testar:
            return testar(ini, pasta)
        faltas = conferir_config(ini)
        if faltas:
            raise ConfigInvalida("; ".join(faltas))
    except ConfigInvalida as e:
        print(f"Coletor parado: {e}", file=sys.stderr)
        return 5
    preparar_log(pasta)
    if args.medir:
        return medir(ini, pasta, enviar=args.enviar)
    return batida(ini, pasta, forcar=args.agora, enviar=not args.sem_enviar)
