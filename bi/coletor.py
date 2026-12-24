"""Coletor: lê o banco do ERP de produção e manda o cache ao site, sem o painel e sem a cópia do banco.

Para que serve: o painel do PC (app.py) só manda dados novos quando alguém traz a cópia do banco e deixa a janela aberta.
O coletor roda numa máquina da rede do servidor do ERP (um contêiner Docker; deploy/coletor), conecta no Firebird de
produção e faz o mesmo trabalho sozinho, nos horários de [coletor] no config.ini dele.

O que ele reaproveita, sem mudar: a extração (bi/cache.py Cache.atualizar), a conexão somente leitura (bi/fb.py) e o
envio ao site (bi/publicacao.py Envio: o mesmo pacote, a mesma chave, a mesma assinatura, a mesma rota). O site não sabe
se o pacote veio do PC ou do coletor.

A leitura só lê. Duas coisas valem para qualquer usuário do Firebird: a transação é somente leitura (o próprio banco
recusa INSERT, UPDATE, DELETE e criação de tabela nela) e a conexão só manda SELECT (bi/fb.py recusa o resto antes de
chegar ao banco). Todo o SQL que vai ao ERP está escrito neste repositório, em bi/cache.py (a extração), aqui (o teste
de conexão e a medição) e em bi/fb_gravacao.py (a gravação, abaixo); nada vem de fora, e tests/test_coletor.py confere
um por um. Uma terceira trava depende do
usuário: com um usuário só de leitura (GRANT SELECT nas tabelas da extração; --permissoes mostra como criar), o banco
recusa a gravação também pela permissão. Em 15/12/2026 o usuário e o TI decidiram usar o SYSDBA, que pode tudo: nesse
caso valem as duas primeiras, e o teste de conexão avisa.

Como roda: em "batidas". A cada 20 segundos o laço confere se há o que fazer e, se houver, chama uma batida num processo à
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

O sinal ao site: a cada volta do laço (e a cada 10 segundos durante uma leitura) o coletor manda ao site um sinal
pequeno, assinado com a chave do envio: a agenda, a próxima leitura, a leitura em andamento e as últimas leituras. É o
que a página Sincronização do site mostra (bi/sincronizacao.py). O sinal é só informação: se o site não responde, a
leitura do ERP segue igual.

O pedido do site: a resposta do sinal pode trazer o número de um pedido de "Sincronizar agora", feito por um
administrador na página. O coletor então faz uma leitura como a da agenda (as mesmas consultas, só SELECT) e manda os
dados. É a única coisa que o site consegue pedir: nada do que ele responde vira comando ou consulta. O coletor recusa o
pedido se a última leitura terminou há menos de intervalo_pedido_min (15 minutos; 0 desliga a regra): cada leitura
ocupa o servidor do ERP por uns 6 minutos. Pelo mesmo motivo, o horário da agenda que chega menos de
intervalo_pedido_min depois do fim de uma leitura (ou no meio dela) é dado como atendido por ela, sem ler de novo.

A gravação no ERP: duas coisas só, o limite e o prazo de um cliente (página de crédito, bi/gravacao.py) e o setor de
um funcionário (página Custo Pessoal, bi/gravacao_setor.py), e só com [gravacao] ligada = sim no config.ini daqui (o
padrão é desligada, e o site não consegue ligar; a mesma chave liga as duas). A resposta do sinal pode trazer ordens de
gravação, pedidas no site por quem tem a permissão. Cada ordem vem assinada com a chave do envio e traz só campos (o
cliente, o limite e o prazo de antes e os novos; ou o funcionário, o CPF e o setor de antes e o novo), nunca SQL
(bi/ordem_gravacao.py). O laço confere a assinatura e chama um processo à parte (--gravar), que confere de novo e grava
com a conexão e a instrução de cada tipo em bi/fb_gravacao.py: ele relê o cadastro, recusa se já não está como a pessoa
viu, grava, relê e só então confirma. O sinal conta ao site os tipos de ordem que este coletor sabe atender: o site com
o código anterior ao do setor não manda ordens dele. O resultado volta no
sinal seguinte. Ordem já atendida não é atendida de novo. Se o cadastro do cliente está em uso no ERP naquele instante
(ou o banco não respondeu), nada é gravado e a ordem é tentada de novo no sinal seguinte, até o site desistir dela.
Cada gravação fica em logs/gravacoes.log.

Onde guarda: dados/coletor_gravacoes.json (os resultados das últimas ordens de gravação), dados/coletor_estado.json (o horário já atendido, o cache que o site já tem, as falhas e as 10 últimas
leituras), dados/coletor_andamento.json (a leitura em curso, para a barra da página), dados/coletor.lock (uma batida
por vez) e logs/coletor.log (5 MB por arquivo, 5 arquivos).

Histórico da carteira: sem PostgreSQL, segue no próprio cache (bi/carteira.py CarteiraNoCache).
Planilhas de metas: o coletor não manda; o site fica com as que tem.
"""
from __future__ import annotations

import configparser
import contextlib
import datetime as dt
import hashlib
import hmac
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
ROTA_SINAL = "/api/coletor/sinal"  # a do site (bi/sincronizacao.py)
PAUSA_DO_LACO = 20  # segundos entre uma volta do laço e a outra (a agenda, o sinal e o pedido do site)
SINAL_NA_LEITURA = 10  # segundos entre os sinais durante uma leitura (a barra de andamento da página)
INTERVALO_PEDIDO = 15  # minutos entre o fim de uma leitura e um pedido do site
MAX_HISTORICO = 10  # leituras guardadas no estado e contadas ao site
ESPERADO_PADRAO = 360  # segundos de uma leitura, enquanto não há uma anterior para comparar
CONSULTAS_PADRAO = 34  # as da extração (bi/cache.py), enquanto não há uma leitura anterior para contar
TEMPO_GRAVACAO = 45  # segundos para o processo que grava no ERP terminar (ele leva milésimos; isto é para o banco parado)
MAX_RESULTADOS = 50  # resultados de ordens de gravação guardados (os 20 mais novos vão em cada sinal)
RESULTADOS_NO_SINAL = 20
SIM, NAO = ("sim", "s", "true", "1", "on", "yes"), ("", "nao", "não", "n", "false", "0", "off", "no")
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
    intervalo_pedido: int = INTERVALO_PEDIDO  # minutos entre o fim de uma leitura e um pedido do site (0 = sem regra)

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
            intervalo_pedido = int(g("intervalo_pedido_min", str(INTERVALO_PEDIDO)))
        except ValueError:
            raise ConfigInvalida("intervalo_min, tempo_maximo_min e intervalo_pedido_min em [coletor] no config.ini são "
                                 "números de minutos") from None
        if not 0 <= intervalo_pedido <= 240:
            raise ConfigInvalida(f"intervalo_pedido_min = {intervalo_pedido} em [coletor] no config.ini: use de 0 a 240")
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
                   intervalo=minutos, entre=entre, dias=_dias(g("dias", "todos")), tempo_maximo=tempo_maximo,
                   intervalo_pedido=intervalo_pedido)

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


def gravacao_ligada(ini: configparser.ConfigParser) -> bool:
    """[gravacao] ligada no config.ini do coletor: só "sim" liga. Sem a seção, em branco ou com outra coisa escrita,
    fica desligada (um erro de digitação aqui não liga a gravação nem para as leituras)."""
    return ini.get("gravacao", "ligada", fallback="nao").strip().lower() in SIM


def gravacao_mal_escrita(ini: configparser.ConfigParser) -> str | None:
    """O que está escrito em [gravacao] ligada, se não é sim nem nao (None = está certo)."""
    valor = ini.get("gravacao", "ligada", fallback="nao").strip().lower()
    return None if valor in SIM or valor in NAO else valor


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


def preparar_log_da_gravacao(pasta: Path) -> None:
    """O processo que grava no ERP escreve na saída de erro (docker logs: a saída padrão leva o resultado ao laço) e em
    logs/gravacoes.log, um arquivo só dele: uma leitura pode estar usando o coletor.log na mesma hora."""
    erro = logging.StreamHandler(sys.stderr)
    erro.setFormatter(_SemRastro(FORMATO_LOG))
    saidas: list[logging.Handler] = [erro]
    try:
        (pasta / "logs").mkdir(parents=True, exist_ok=True)
        saidas.append(logging.handlers.RotatingFileHandler(pasta / "logs" / "gravacoes.log", maxBytes=5 * 1024 * 1024,
                                                           backupCount=5, encoding="utf-8"))
        saidas[-1].setFormatter(logging.Formatter(FORMATO_LOG))
    except OSError:
        pass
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
             envio_proxima=None, erro=None, tamanho=envio.estado.get("tamanho"))
    return True


# --- o andamento e o histórico (o que o sinal conta ao site) ---------------------------------------------------------
def _arquivo_andamento(pasta: Path) -> Path:
    return pasta / "dados" / "coletor_andamento.json"


def _ler_json(arquivo: Path) -> dict | None:
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None


class _Andamento:
    """dados/coletor_andamento.json: a leitura em curso (quando começou, em que consulta está, quanto costuma levar),
    que o laço conta ao site para a barra da página Sincronização. É só informação: se não der para gravar, a leitura
    segue."""

    def __init__(self, arquivo: Path, registro: dict, total: int, esperado: float):
        self.arquivo = arquivo
        self.dados = {**registro, "fase": "lendo", "consultas": 0, "total": total, "esperado": esperado}
        self.gravar()

    def gravar(self) -> None:
        try:
            tmp = self.arquivo.with_name(self.arquivo.name + ".tmp")
            tmp.write_text(json.dumps(self.dados, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.arquivo)
        except OSError:
            pass

    def consulta(self) -> None:
        self.dados["consultas"] += 1
        self.gravar()

    def fase(self, nome: str) -> None:
        self.dados["fase"] = nome
        self.gravar()

    def apagar(self) -> None:
        with contextlib.suppress(OSError):
            self.arquivo.unlink(missing_ok=True)


@contextlib.contextmanager
def _contando_consultas(andamento: _Andamento):
    """Cada consulta que bi/fb.py termina (ele anota uma linha no log de depuração) avança o andamento."""
    class Conta(logging.Handler):
        def emit(self, record):
            andamento.consulta()

    log_fb, conta = logging.getLogger("bi.fb"), Conta(logging.DEBUG)
    nivel, propaga = log_fb.level, log_fb.propagate
    log_fb.addHandler(conta)
    log_fb.setLevel(logging.DEBUG)
    log_fb.propagate = False  # as consultas só contam: não vão uma a uma para o log
    try:
        yield
    finally:
        log_fb.removeHandler(conta)
        log_fb.setLevel(nivel)
        log_fb.propagate = propaga


def _leitura_que_cobre(agenda: Agenda, e: dict, marco: dt.datetime) -> dt.datetime | None:
    """O fim da última leitura que chegou ao fim, se ela cobre o horário `marco` da agenda: terminou depois dele ou
    menos de intervalo_pedido_min antes (um pedido do site feito pouco antes do horário). Senão, None."""
    for h in e.get("historico", []):
        fim = _momento(h.get("fim"))
        if fim and h.get("resultado") in ("feito", "envio_pendente"):
            return fim if fim >= marco - dt.timedelta(minutes=agenda.intervalo_pedido) else None
    return None


def _no_historico(e: dict, registro: dict) -> None:
    """Põe a leitura no começo de e["historico"] (ou troca a que já estava lá, pelo começo dela)."""
    outras = [h for h in e.get("historico", []) if h.get("inicio") != registro["inicio"]]
    e["historico"] = [registro, *outras][:MAX_HISTORICO]


def _envio_no_historico(e: dict, extraido_em: str | None, enviou: bool, fim: dt.datetime | None = None) -> None:
    """O resultado do envio na leitura que gerou este cache (a de agora ou uma que ficou com o envio pendente)."""
    for h in e.get("historico", []):
        if extraido_em and h.get("extraido_em") == extraido_em and h.get("resultado") != "sem_envio":
            if enviou:
                h.update(resultado="feito", erro=None, enviado_em=e.get("enviado_em"), tamanho=e.get("tamanho"))
            else:
                h.update(resultado="envio_pendente", erro=e.get("erro"))
            h["fim"] = (fim or dt.datetime.now()).isoformat(timespec="seconds")
            return


def batida(ini: configparser.ConfigParser, pasta: Path, forcar: bool = False, enviar: bool = True,
           agora: dt.datetime | None = None, pedido: int | None = None) -> int:
    """Uma batida: extrai se chegou a hora (ou com forcar) e envia o que o site ainda não tem. Devolve FEITO,
    FALHA_EXTRACAO, FALHA_ENVIO ou OCUPADO (outra batida em andamento). pedido: o número do pedido de "Sincronizar
    agora" do site que esta leitura atende (lê na hora, como forcar)."""
    agora = agora or dt.datetime.now()
    comeco = time.monotonic()
    relogio_da_batida = lambda: agora + dt.timedelta(seconds=time.monotonic() - comeco)  # noqa: E731
    agenda = Agenda.do_ini(ini)
    dados = pasta / "dados"
    dados.mkdir(parents=True, exist_ok=True)
    forcar = forcar or pedido is not None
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
        saida, cache, extraiu, andamento = FEITO, None, False, None
        ler = forcar or hora_de_extrair(agenda, e, agora)
        if ler and not forcar:  # um horário da agenda: uma leitura que acabou de terminar já vale por ele
            marco = agenda.marco(agora)
            coberto = _leitura_que_cobre(agenda, e, marco)
            if coberto:
                log.info("horário das %s atendido pela leitura que terminou às %s: não leio de novo", f"{marco:%H:%M}",
                         f"{coberto:%H:%M}")
                e["atendido"] = marco.isoformat(timespec="seconds")
                estado.gravar()
                ler = False
        try:
            if ler:
                origem = "pedido" if pedido is not None else "manual" if forcar else "agenda"
                registro = {"inicio": relogio_da_batida().isoformat(timespec="seconds"), "origem": origem,
                            "pedido": pedido}
                andamento = _Andamento(_arquivo_andamento(pasta), registro, e.get("consultas") or CONSULTAS_PADRAO,
                                       e.get("duracao") or ESPERADO_PADRAO)
                # Passou do tempo máximo: sai na hora. A conexão cai e o Firebird desfaz a transação.
                relogio = threading.Timer(agenda.tempo_maximo * 60, lambda: os._exit(TEMPO_ESGOTADO))
                relogio.daemon = True
                relogio.start()
                try:
                    log.info("lendo o ERP (%s)", f"pedido {pedido} do site" if pedido is not None else
                             "pedido na hora" if forcar else f"horário das {agenda.marco(agora):%H:%M}")
                    cache = _cache(ini, pasta)
                    with _contando_consultas(andamento):
                        extraiu = _extrair(cache, estado, agenda, agora)
                    if not extraiu:
                        saida = FALHA_EXTRACAO
                        registro.update(resultado="falhou", erro=e.get("erro"))
                    else:
                        if andamento.dados["consultas"]:
                            e["consultas"] = andamento.dados["consultas"]
                        registro.update(resultado="envio_pendente" if enviar else "sem_envio", erro=None,
                                        extraido_em=e.get("extraido_em"), duracao=e.get("duracao"),
                                        data_ref=e.get("data_ref"))
                        if not enviar:  # pediram sem enviar: o cache fica na pasta e nenhuma batida seguinte o manda
                            e["cache"] = e.get("enviado")
                finally:
                    relogio.cancel()
                registro["fim"] = relogio_da_batida().isoformat(timespec="seconds")
                _no_historico(e, registro)
                estado.gravar()
            # O que acabou de ser lido vai sempre (a hora da leitura, que identifica o cache, só tem os segundos).
            if enviar and saida == FEITO and (extraiu or hora_de_enviar(e, agora)):
                cache = cache or _cache(ini, pasta)
                if cache.pronto() and cache.info.get("extraido_em") == e.get("cache"):
                    if andamento:
                        andamento.fase("enviando")
                    enviou = _enviar(ini, cache, estado, agora)
                    if not enviou:
                        saida = FALHA_ENVIO
                    _envio_no_historico(e, cache.info.get("extraido_em"), enviou, relogio_da_batida())
                else:  # o cache da pasta não é o que o estado diz (trocado à mão): não manda o que não extraiu
                    log.warning("o cache em %s não é o da última leitura; nada foi enviado", cache.arquivo)
                    e["cache"] = e.get("enviado")
                estado.gravar()
            e["batida"] = dt.datetime.now().isoformat(timespec="seconds")
            estado.gravar()
            return saida
        finally:
            if andamento:
                andamento.apagar()


# --- o sinal ao site -------------------------------------------------------------------------------------------------
def _assinar(chave: str, data: str, hash_corpo: str) -> str:
    """A mesma assinatura do envio dos dados (bi/publicacao.py assinar), escrita aqui para o laço não carregar o DuckDB
    e o pandas só para mandar um sinal."""
    return hmac.new(chave.encode(), f"{data}\n{hash_corpo}".encode(), hashlib.sha256).hexdigest()


def montar_sinal(agenda: Agenda, estado: dict, agora: dt.datetime, andamento: dict | None = None,
                 recusado: dict | None = None, gravacao: dict | None = None) -> dict:
    """O que o coletor conta ao site: a agenda, a leitura em andamento, as últimas leituras e a falha de que está
    se recuperando. recusado: o pedido do site que ele não vai atender, com o motivo. gravacao: se a gravação no ERP
    está ligada aqui e os resultados das últimas ordens (None: um coletor que não grava)."""
    iso = lambda m: m.isoformat(timespec="seconds") if m else None  # noqa: E731
    nova_tentativa = estado.get("extracao_proxima") or estado.get("envio_proxima")
    return {"v": 1, "agora": iso(agora), "agenda": agenda.descricao(), "proxima": iso(agenda.proximo(agora)),
            "marco": iso(agenda.marco(agora)), "intervalo_pedido_min": agenda.intervalo_pedido,
            "tempo_maximo_min": agenda.tempo_maximo, "andamento": andamento,
            "ultimas": list(estado.get("historico", []))[:MAX_HISTORICO],
            "espera": {"erro": estado.get("erro") if nova_tentativa else None, "proxima": nova_tentativa},
            "recusado": recusado, "gravacao": gravacao}


def enviar_sinal(ini: configparser.ConfigParser, corpo: dict, espera: float = 10.0) -> tuple[dict | None, str | None]:
    """Manda o sinal ao site: (a resposta, None) ou (None, por que não deu). Nunca levanta: o sinal é só informação, e
    a leitura do ERP não depende dele."""
    destino = ini.get("publicacao", "enviar_para", fallback="").strip().rstrip("/")
    chave = ini.get("publicacao", "chave", fallback="").strip()
    try:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        data = str(int(time.time()))
        req = urllib.request.Request(destino + ROTA_SINAL, data=dados, method="POST", headers={
            "Content-Type": "application/json", "User-Agent": "BIMetasMaisVida-coletor/1.0", "X-BI-Data": data,
            "X-BI-Assinatura": _assinar(chave, data, hashlib.sha256(dados).hexdigest())})
        with urllib.request.urlopen(req, timeout=espera) as r:
            resposta = json.loads(r.read(65536) or b"{}")
        return (resposta, None) if isinstance(resposta, dict) else (None, "resposta em formato desconhecido")
    except urllib.error.HTTPError as e:
        return None, f"o site respondeu {e.code}"
    except Exception as e:
        return None, limpo(getattr(e, "reason", e), 160)


class _Sinais:
    """Os sinais do laço, com um aviso só quando o site para de responder e outro quando volta. gravacoes: as ordens
    de gravação no ERP (o estado delas vai em todo sinal)."""

    def __init__(self, gravacoes: "_Gravacoes | None" = None):
        self.respondeu: bool | None = None
        self.gravacoes = gravacoes

    def enviar(self, ini, agenda: Agenda, estado: dict, agora: dt.datetime, andamento: dict | None = None,
               recusado: dict | None = None) -> dict | None:
        gravacao = self.gravacoes.para_o_sinal(ini) if self.gravacoes else None
        resposta, erro = enviar_sinal(ini, montar_sinal(agenda, estado, agora, andamento, recusado, gravacao))
        if erro and self.respondeu is not False:
            log.warning("o site não respondeu ao sinal (%s); a leitura do ERP segue normalmente", erro)
        elif not erro and self.respondeu is False:
            log.info("o site voltou a responder ao sinal")
        self.respondeu = not erro
        return resposta


# --- a gravação no ERP (o limite e o prazo de um cliente) --------------------------------------------------------------
def _resultado_limpo(r, ids: set[int]) -> dict | None:
    """Um resultado que o processo de gravação devolveu, só com os campos conhecidos (None se não é de uma das ordens)."""
    if not isinstance(r, dict) or isinstance(r.get("id"), bool) or r.get("id") not in ids:
        return None
    if r.get("resultado") not in ("gravado", "ja_estava", "recusado", "ocupado", "falhou"):
        return None
    numero = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else None  # noqa: E731
    saida = {"id": r["id"], "pedida_em": None, "em": str(r.get("em") or "")[:19], "resultado": r["resultado"],
             "codigo": str(r["codigo"])[:20] if r.get("codigo") else None,
             "motivo": limpo(r["motivo"]) if r.get("motivo") else None, "limite_lido": numero(r.get("limite_lido")),
             "prazo_lido": numero(r.get("prazo_lido")),
             "prazo_lido_nome": str(r["prazo_lido_nome"])[:100] if r.get("prazo_lido_nome") else None}
    if "setor_lido" in r:  # a ordem de setor: o setor que estava no cadastro do funcionário
        saida.update({"setor_lido": numero(r.get("setor_lido")),
                      "setor_lido_nome": str(r["setor_lido_nome"])[:100] if r.get("setor_lido_nome") else None})
    return saida


def gravar(ini: configparser.ConfigParser, entrada: str) -> dict:
    """O processo que grava (--gravar): recebe as ordens que o laço já conferiu, confere cada uma de novo (assinatura,
    formato e validade) e atende com bi/fb_gravacao.py. Devolve {"resultados": [...]}, um por ordem. Com a gravação
    desligada no config.ini, não abre o banco."""
    from .ordem_gravacao import MAX_POR_VEZ, OrdemInvalida, conferir

    agora = dt.datetime.now().isoformat(timespec="seconds")
    try:
        cruas = json.loads(entrada or "{}").get("ordens")
    except (ValueError, AttributeError):
        cruas = None
    if not isinstance(cruas, list):
        return {"resultados": []}
    chave, ordens, resultados = ini.get("publicacao", "chave", fallback="").strip(), [], []
    ligada = gravacao_ligada(ini)
    for crua in cruas[:MAX_POR_VEZ]:
        id_ = crua.get("id") if isinstance(crua, dict) else None
        try:
            o = conferir(chave, crua)
        except OrdemInvalida as e:
            log.warning("ordem de gravação %s recusada: %s", id_, e)
            resultados.append({"id": id_, "em": agora, "resultado": "recusado", "codigo": "invalida", "motivo": str(e)})
            continue
        if not ligada:
            resultados.append({"id": o["id"], "em": agora, "resultado": "recusado", "codigo": "desligada",
                               "motivo": "a gravação no ERP está desligada no coletor"})
            continue
        ordens.append(o)
    if ordens:
        from .fb_gravacao import executar  # só aqui: é o único lugar que carrega a conexão de gravação

        resultados += executar(ini["banco"], ordens)
    return {"resultados": resultados}


class _Gravacoes:
    """As ordens de gravação no ERP que chegam na resposta do sinal (no laço). Guarda em dados/coletor_gravacoes.json
    os resultados das últimas, para contar ao site em todo sinal e para nunca atender a mesma ordem duas vezes. Uma
    ordem é o número dela mais a hora do pedido (pedida_em): o resultado leva os dois, e o site só o aceita para o
    pedido que tem os dois iguais."""

    def __init__(self, pasta: Path, comando: list[str] | None):
        self.arquivo = pasta / "dados" / "coletor_gravacoes.json"
        self.comando = comando  # o que roda o processo que grava (None: este coletor não grava)
        dados = _ler_json(self.arquivo) or {}
        guardados = dados.get("resultados") if isinstance(dados.get("resultados"), list) else []
        self.resultados: list[dict] = [r for r in guardados if isinstance(r, dict) and isinstance(r.get("id"), int)
                                       ][:MAX_RESULTADOS]

    def para_o_sinal(self, ini: configparser.ConfigParser) -> dict:
        from .ordem_gravacao import TIPOS

        ligada = bool(self.comando) and gravacao_ligada(ini)
        return {"ligada": ligada, "tipos": list(TIPOS),
                "resultados": [{k: v for k, v in r.items() if k != "final"} for r in self.resultados[:RESULTADOS_NO_SINAL]]}

    def _guardar(self, novos: list[dict]) -> None:
        ids = {(r["id"], r.get("pedida_em")) for r in novos}
        self.resultados = [*novos, *(r for r in self.resultados if (r.get("id"), r.get("pedida_em")) not in ids)
                           ][:MAX_RESULTADOS]
        try:
            self.arquivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.arquivo.with_name(self.arquivo.name + ".tmp")
            tmp.write_text(json.dumps({"resultados": self.resultados}, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.arquivo)
        except OSError as e:  # sem o arquivo, a memória deste processo ainda segura a repetição
            log.warning("não deu para guardar os resultados das gravações: %s", e)

    def atender(self, ini: configparser.ConfigParser, resposta: dict | None) -> bool:
        """Atende as ordens da resposta do site. True se há resultado novo para contar a ele. Nunca levanta: um erro
        aqui não pode parar o laço, que é quem faz as leituras do ERP."""
        try:
            return self._atender(ini, resposta)
        except Exception:
            log.exception("erro ao atender as ordens de gravação do site; as leituras seguem normalmente")
            return False

    def _atender(self, ini: configparser.ConfigParser, resposta: dict | None) -> bool:
        from .ordem_gravacao import MAX_POR_VEZ, OrdemInvalida, conferir

        cruas = resposta.get("gravacoes") if isinstance(resposta, dict) else None
        if not isinstance(cruas, list) or not cruas:
            return False
        agora = dt.datetime.now().isoformat(timespec="seconds")
        chave = ini.get("publicacao", "chave", fallback="").strip()
        atendidas = {(r["id"], r.get("pedida_em")) for r in self.resultados if r.get("final")}
        ligada = self.para_o_sinal(ini)["ligada"]
        inteiro = lambda v: isinstance(v, int) and not isinstance(v, bool) and v > 0  # noqa: E731
        novas, novos, pedidas = [], [], {}  # pedidas: número da ordem -> a hora do pedido
        for crua in cruas[:MAX_POR_VEZ]:
            id_, pedida = (crua.get("id"), crua.get("pedida_em")) if isinstance(crua, dict) else (None, None)
            try:
                o = conferir(chave, crua)
            except OrdemInvalida as e:
                log.warning("ordem de gravação %s do site recusada: %s", id_, e)
                if inteiro(id_) and inteiro(pedida) and (id_, pedida) not in atendidas:
                    novos.append({"id": id_, "pedida_em": pedida, "em": agora, "resultado": "recusado",
                                  "codigo": "invalida", "motivo": limpo(e)})
                continue
            if (o["id"], o["pedida_em"]) in atendidas or o["id"] in pedidas:  # já atendida: o resultado segue no sinal
                continue
            if not ligada:
                novos.append({"id": o["id"], "pedida_em": o["pedida_em"], "em": agora, "resultado": "recusado",
                              "codigo": "desligada", "motivo": "a gravação no ERP está desligada no coletor"})
                continue
            pedidas[o["id"]] = o["pedida_em"]
            novas.append(crua)
        ids = set(pedidas)
        if novas:
            log.info("o site pediu %d gravação(ões) no ERP: ordem %s", len(novas), ", ".join(str(i) for i in sorted(ids)))
            motivo = None
            try:
                processo = subprocess.run(self.comando, input=json.dumps({"ordens": novas}).encode("utf-8"),
                                          stdout=subprocess.PIPE, timeout=TEMPO_GRAVACAO)
                saida = json.loads(processo.stdout.decode("utf-8") or "{}")
                vindos = [x for x in (_resultado_limpo(r, ids) for r in saida.get("resultados", [])) if x]
            except subprocess.TimeoutExpired:
                vindos, motivo = [], f"a gravação passou de {TEMPO_GRAVACAO} s e foi encerrada"
            except Exception as e:
                vindos, motivo = [], f"o processo de gravação não respondeu: {limpo(e, 160)}"
            for r in vindos:
                r["pedida_em"] = pedidas[r["id"]]
                # a que achou o registro em uso é tentada de novo; a que o processo recusou sem abrir o banco, também
                r["final"] = r["resultado"] != "ocupado" and r.get("codigo") not in ("invalida", "desligada")
                novos.append(r)
            # Sem resposta para uma ordem: não se sabe se gravou. Na nova tentativa, o coletor relê o cadastro e diz.
            for id_ in sorted(ids - {r["id"] for r in vindos}):
                novos.append({"id": id_, "pedida_em": pedidas[id_], "em": agora, "resultado": "ocupado",
                              "motivo": motivo or "o processo de gravação não devolveu o resultado desta ordem"})
            if motivo:
                log.warning("gravação no ERP: %s", motivo)
        if not novos:
            return False
        self._guardar(novos)
        return True


def _recusa(agenda: Agenda, estado: dict, agora: dt.datetime) -> str | None:
    """Por que o coletor não atende um pedido do site agora (None = atende): a última leitura terminou há menos de
    intervalo_pedido_min. Vale o que o coletor sabe, e não o que o site diz."""
    if not agenda.intervalo_pedido:
        return None
    for h in estado.get("historico", []):
        fim = _momento(h.get("fim"))
        if fim and h.get("resultado") in ("feito", "envio_pendente", "sem_envio"):  # as que leram o ERP até o fim
            libera = fim + dt.timedelta(minutes=agenda.intervalo_pedido)
            if agora < libera:
                return (f"a última leitura terminou às {fim:%H:%M}; o coletor só atende outro pedido a partir das "
                        f"{libera:%H:%M}")
            return None
    return None


def _andamento_de_outra_batida(pasta: Path) -> dict | None:
    """O andamento de uma leitura que o laço não chamou (um --agora rodado à mão). Se o arquivo existe e ninguém está
    lendo, ele sobrou de uma leitura interrompida (o contêiner caiu no meio): apaga."""
    arquivo = _arquivo_andamento(pasta)
    if not arquivo.exists():
        return None
    with trava(pasta / "dados" / "coletor.lock") as livre:
        if livre:
            with contextlib.suppress(OSError):
                arquivo.unlink(missing_ok=True)
            return None
    return _ler_json(arquivo)


def _fechar_batida(pasta: Path, agenda: Agenda, estourou: bool) -> None:
    """Depois de uma batida: se sobrou o andamento, ela foi encerrada à força no meio da leitura. A leitura entra no
    histórico como falha e, se passou do tempo máximo, a próxima tentativa espera como numa falha de leitura (uma
    leitura travada não emenda na outra)."""
    arquivo = _arquivo_andamento(pasta)
    a = _ler_json(arquivo)
    if a is None:
        return
    agora = dt.datetime.now()
    motivo = (f"a leitura passou de {agenda.tempo_maximo} min e foi encerrada" if estourou
              else "a leitura foi interrompida")
    estado = Estado(pasta / "dados" / "coletor_estado.json")
    e = estado.dados
    if a.get("inicio") and not any(h.get("inicio") == a["inicio"] for h in e.get("historico", [])):
        _no_historico(e, {"inicio": a["inicio"], "origem": a.get("origem") or "agenda", "pedido": a.get("pedido"),
                          "resultado": "falhou", "erro": motivo, "fim": agora.isoformat(timespec="seconds")})
    if estourou and a.get("fase") != "enviando":
        e["extracao_falhas"] = e.get("extracao_falhas", 0) + 1
        espera = ESPERAS_EXTRACAO[min(e["extracao_falhas"], len(ESPERAS_EXTRACAO)) - 1]
        e["extracao_proxima"] = (agora + dt.timedelta(minutes=espera)).isoformat(timespec="seconds")
        e["erro"] = f"extração: {motivo}"
    estado.gravar()
    with contextlib.suppress(OSError):
        arquivo.unlink(missing_ok=True)


# --- o laço (o que o contêiner roda) ---------------------------------------------------------------------------------
def _config_conferida(arquivo_config: Path) -> tuple[configparser.ConfigParser, Agenda]:
    ini = ler_config(arquivo_config)
    faltas = conferir_config(ini)
    if faltas:
        raise ConfigInvalida("; ".join(faltas))
    return ini, Agenda.do_ini(ini)


def laco(arquivo_config: Path, pasta: Path, comando: list[str], pausa: float = PAUSA_DO_LACO,
         parar: threading.Event | None = None, comando_gravar: list[str] | None = None) -> int:
    """Fica no ar: a cada volta (20 segundos) relê o config.ini, manda o sinal ao site e, havendo o que fazer (um
    horário da agenda, um envio pendente ou um pedido do site), chama uma batida num processo à parte (`comando`).
    Durante a batida, manda o andamento da leitura a cada 10 segundos. Encerra a batida que passar do tempo máximo.
    SIGTERM (docker stop) e Ctrl+C encerram tudo na hora. Com o config.ini errado não sai (o contêiner ficaria
    reiniciando): avisa e espera a correção. parar: para os testes encerrarem o laço sem sinal. comando_gravar: o
    processo que atende as ordens de gravação no ERP que vêm na resposta do sinal (None: este coletor não grava)."""
    if parar is None:
        parar = threading.Event()
        for sinal in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sinal, lambda *_: parar.set())
    gravacoes = _Gravacoes(pasta, comando_gravar)
    ultimo_aviso, anunciado, sinais = None, False, _Sinais(gravacoes)
    arquivo_estado = pasta / "dados" / "coletor_estado.json"
    while not parar.is_set():
        trabalho, extra = False, []
        try:
            ini, agenda = _config_conferida(arquivo_config)
            agora = dt.datetime.now()
            if not anunciado:
                proximo, anunciado = agenda.proximo(agora), True
                log.info("coletor no ar: lê o ERP %s; próxima leitura %s", agenda.descricao(),
                         f"em {proximo:%d/%m às %H:%M}" if proximo else "sem horário nos próximos dias")
            estado = Estado(arquivo_estado).dados
            trabalho = "atendido" not in estado or ha_o_que_fazer(agenda, estado, agora)
            ultimo_aviso = None
            # O sinal: conta ao site como o coletor está e traz o pedido de "Sincronizar agora", se houver.
            resposta = sinais.enviar(ini, agenda, estado, agora, andamento=_andamento_de_outra_batida(pasta))
            if gravacoes.atender(ini, resposta):  # o resultado da gravação vai logo, sem esperar a próxima volta
                sinais.enviar(ini, agenda, estado, agora, andamento=_andamento_de_outra_batida(pasta))
            pedido = resposta.get("pedido") if resposta else None
            if isinstance(pedido, int) and not isinstance(pedido, bool) and pedido > 0:
                motivo = _recusa(agenda, estado, agora)
                if motivo:
                    log.info("pedido %d do site recusado: %s", pedido, motivo)
                    sinais.enviar(ini, agenda, estado, agora, recusado={"pedido": pedido, "motivo": motivo})
                else:
                    log.info("o site pediu uma sincronização agora (pedido %d)", pedido)
                    trabalho, extra = True, ["--pedido", str(pedido)]
        except ConfigInvalida as e:
            if str(e) != ultimo_aviso:  # avisa uma vez, e de novo se o erro mudar
                log.error("coletor parado até o config.ini ser corrigido: %s", e)
                ultimo_aviso = str(e)
            trabalho = False
        if trabalho:
            processo = subprocess.Popen(comando + extra)
            limite = time.monotonic() + agenda.tempo_maximo * 60 + FOLGA_DO_LACO
            proximo_sinal, estourou = time.monotonic() + SINAL_NA_LEITURA, False
            while processo.poll() is None:
                if parar.is_set() or time.monotonic() > limite:
                    estourou = not parar.is_set()
                    if estourou:
                        log.error("a batida passou de %d min e foi encerrada", agenda.tempo_maximo)
                    processo.kill()
                    processo.wait()
                    break
                if time.monotonic() >= proximo_sinal:  # a barra de andamento da página
                    proximo_sinal = time.monotonic() + SINAL_NA_LEITURA
                    andamento = _ler_json(_arquivo_andamento(pasta))
                    if andamento:
                        resposta = sinais.enviar(ini, agenda, Estado(arquivo_estado).dados, dt.datetime.now(),
                                                 andamento=andamento)
                        if gravacoes.atender(ini, resposta):  # a gravação não espera a leitura terminar
                            sinais.enviar(ini, agenda, Estado(arquivo_estado).dados, dt.datetime.now(),
                                          andamento=andamento)
                parar.wait(1)
            _fechar_batida(pasta, agenda, estourou or processo.returncode == TEMPO_ESGOTADO)
            if not parar.is_set():  # o resultado vai logo, sem esperar a próxima volta
                sinais.enviar(ini, agenda, Estado(arquivo_estado).dados, dt.datetime.now())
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

    escrever("3. Gravação no ERP")
    if gravacao_mal_escrita(ini) is not None:
        falhou(f"ligada = {gravacao_mal_escrita(ini)!r} em [gravacao] no config.ini: escreva sim ou nao (do jeito que "
               "está, conta como desligada)")
    elif gravacao_ligada(ini):
        aviso("LIGADA ([gravacao] ligada = sim): este coletor muda o limite e o prazo de um cliente quando alguém com "
              "a permissão pede no site, e nada além disso (bi/fb_gravacao.py). Cada gravação fica em logs/gravacoes.log")
    else:
        ok("desligada: este coletor só lê (para ligar, [gravacao] ligada = sim no config.ini)")

    escrever("4. Histórico da carteira")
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

    escrever("5. Site")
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
    ap.add_argument("--pedido", type=int, metavar="N", help="com --uma-vez: lê e envia agora, atendendo o pedido N do "
                                                            "site (é o laço que usa)")
    ap.add_argument("--testar", action="store_true", help="confere o banco, as permissões, o histórico e o site")
    ap.add_argument("--medir", action="store_true", help="uma extração medida (tempo de cada consulta, memória, "
                                                        "transações); só envia com --enviar")
    ap.add_argument("--enviar", action="store_true", help="com --medir: manda o cache ao site no fim")
    ap.add_argument("--sem-enviar", action="store_true", help="com --agora ou --uma-vez: extrai e não manda ao site")
    ap.add_argument("--permissoes", action="store_true", help="mostra o SQL das permissões de leitura no Firebird")
    ap.add_argument("--gravar", action="store_true", help="atende as ordens de gravação no ERP que chegam pela entrada "
                                                         "padrão (é o laço que usa)")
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
    if args.gravar:  # as ordens entram pela entrada padrão e os resultados saem pela saída, em JSON; o log vai à parte
        try:
            ini = ler_config(arquivo)
            faltas = conferir_config(ini)
            if faltas:
                raise ConfigInvalida("; ".join(faltas))
        except ConfigInvalida as e:
            print(f"Coletor parado: {e}", file=sys.stderr)
            return 5
        preparar_log_da_gravacao(pasta)
        # Só letras sem acento na saída (os acentos vão escritos como \uXXXX): o laço lê igual em qualquer máquina.
        sys.stdout.write(json.dumps(gravar(ini, sys.stdin.read()), ensure_ascii=True))
        return 0
    if not (args.testar or args.medir or args.uma_vez or args.agora or args.pedido is not None):  # o laço: fica no ar
        # mesmo com o config errado
        preparar_log(pasta, arquivo=False)
        base = [sys.executable, str(raiz / "coletor.py"), "--config", str(arquivo), "--pasta", str(pasta)]
        return laco(arquivo, pasta, [*base, "--uma-vez"], comando_gravar=[*base, "--gravar"])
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
    return batida(ini, pasta, forcar=args.agora, enviar=not args.sem_enviar, pedido=args.pedido)
