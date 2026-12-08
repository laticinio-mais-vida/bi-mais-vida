"""Faturamentos das áreas da Bahia: em que dias cada área comercial fatura e o ritmo de cada vendedor por eles.

Só as contas, sem banco e sem cache: os dias de faturamento vêm de Gestão › Configurar (tabela areas_faturamento, lida
por bi/gestao.py) e o tamanho de cada área para o vendedor vem das vendas (bi/metas.py). A página Metas explica a regra
com as palavras da tela (texto de abertura de bi/metas.py, bloco "Ritmo da Bahia pelos faturamentos").

Datas de faturamento de uma área: todo dia da semana marcado na configuração, dentro do mês. Na área quinzenal, só as
semanas que caem de 14 em 14 dias a partir da semana da data de referência. O faturamento que cairia num feriado ou
num domingo é antecipado para o dia anterior que não seja feriado nem domingo (o sábado serve); se com isso ele muda de
mês, conta no mês em que caiu.

Ritmo de um vendedor: cada área da carteira dele vale o que os clientes dela compraram na base (os 2 meses fechados
antes), e esse valor é repartido por igual entre os faturamentos da área no mês. O ritmo esperado num dia é a soma dos
faturamentos que já aconteceram. A área sem dia de faturamento configurado segue pelos dias úteis, com o peso dela.
"""
from __future__ import annotations

import calendar
import datetime as dt
from collections import defaultdict

UM_DIA = dt.timedelta(days=1)
QUINZENA = 14  # dias entre dois faturamentos da área quinzenal
MESES_DA_BASE = 2  # meses fechados que dão o tamanho de cada área para o vendedor
PARTE_DO_DIA = 0.25  # o dia da semana com esta parte das notas da área (ou mais) entra na sugestão
SEMANAS_OBSERVADAS = 13  # semanas de notas, até a data dos dados, em que a sugestão olha
DIAS_ISO = (1, 2, 3, 4, 5, 6)  # segunda a sábado: domingo não tem faturamento


def fim_do_mes(mes: dt.date) -> dt.date:
    return mes.replace(day=calendar.monthrange(mes.year, mes.month)[1])


def mes_antes(mes: dt.date, n: int = 1) -> dt.date:
    """O 1º dia do mês n meses antes de `mes`."""
    for _ in range(n):
        mes = (mes.replace(day=1) - UM_DIA).replace(day=1)
    return mes


def pode_faturar(cal, dia: dt.date, regiao: str) -> bool:
    """Dia em que pode haver faturamento: não é domingo nem feriado (o sábado pode)."""
    return dia.weekday() != 6 and cal.dia(dia, regiao)["tipo"] != "feriado"


def antecipar(cal, dia: dt.date, regiao: str) -> dt.date:
    """O próprio dia ou, se for feriado ou domingo, o dia anterior em que pode haver faturamento."""
    for _ in range(15):
        if pode_faturar(cal, dia, regiao):
            break
        dia -= UM_DIA
    return dia


def _segunda(dia: dt.date) -> dt.date:
    return dia - dt.timedelta(days=dia.weekday())


def datas(cal, regra: dict | None, inicio: dt.date, fim: dt.date, regiao: str = "BA") -> list[dt.date]:
    """As datas de faturamento de uma área de `inicio` a `fim` (inclusive). regra: {"dias": [1 = segunda ... 6 =
    sábado], "quinzenal": data de referência ou None}. Olha uma semana além do fim: o faturamento de lá que um feriado
    antecipa para dentro do período conta aqui."""
    dias = set((regra or {}).get("dias") or [])
    if not dias:
        return []
    ref = (regra or {}).get("quinzenal")
    semana_ref = _segunda(ref) if ref else None
    saida = set()
    d = inicio
    while d <= fim + dt.timedelta(days=7):
        if d.isoweekday() in dias and (semana_ref is None or (_segunda(d) - semana_ref).days % QUINZENA == 0):
            x = antecipar(cal, d, regiao)
            if inicio <= x <= fim:
                saida.add(x)
        d += UM_DIA
    return sorted(saida)


class Plano:
    """O período de um vendedor pelos faturamentos: quanto do período vale cada dia de faturamento (eventos), quantos
    faturamentos caem em cada dia (contagem) e a parte que segue pelos dias úteis (resto: as áreas sem dia)."""

    def __init__(self, eventos: dict[dt.date, float], contagem: dict[dt.date, int], resto: float, areas: int,
                 areas_sem_dia: int):
        self.eventos = dict(sorted(eventos.items()))
        self.contagem = dict(sorted(contagem.items()))
        self.resto = resto
        self.areas, self.areas_sem_dia = areas, areas_sem_dia

    def fracao(self, ate: dt.date, uteis: float) -> float:
        """O ritmo esperado até `ate`; uteis: o ritmo pelos dias úteis nesse dia (vale para a parte sem dia)."""
        return min(1.0, sum(v for d, v in self.eventos.items() if d <= ate) + self.resto * uteis)

    def feitos(self, ate: dt.date) -> int:
        return sum(n for d, n in self.contagem.items() if d <= ate)

    @property
    def total(self) -> int:
        return sum(self.contagem.values())

    def proximo(self, ate: dt.date) -> dt.date | None:
        return next((d for d in self.contagem if d > ate), None)

    def resumo(self, ate: dt.date, uteis: float) -> dict:
        """O que a página mostra do vendedor."""
        prox = self.proximo(ate)
        return {"ritmo": self.fracao(ate, uteis), "feitos": self.feitos(ate), "total": self.total,
                "areas": self.areas, "areas_sem_dia": self.areas_sem_dia, "sem_dia": round(self.resto, 4),
                "proximo": prox.isoformat() if prox else None,
                "dias": {d.isoformat(): n for d, n in self.contagem.items()}}


def plano(cal, regiao: str, meses: list[dt.date], pesos: dict[int, float], regras: dict[int, dict],
          memo: dict | None = None) -> Plano | None:
    """O plano de um vendedor nos meses. pesos: {área: venda dos clientes dela na base}; regras: {área: regra do
    faturamento}. Os meses pesam pelos dias úteis de cada um (como no ritmo pelos dias úteis). None = nenhuma área dele
    tem dia de faturamento (ou ele não tem venda na base): o vendedor segue pelos dias úteis."""
    pesos = {a: w for a, w in pesos.items() if w > 0}
    total = sum(pesos.values())
    if not total or not any(regras.get(a, {}).get("dias") for a in pesos):
        return None
    memo = {} if memo is None else memo
    uteis = {m: sum(x["peso"] for x in cal.dias_do_mes(m.year, m.month, regiao)) for m in meses}
    soma_uteis = sum(uteis.values())
    eventos: dict[dt.date, float] = defaultdict(float)
    contagem: dict[dt.date, int] = defaultdict(int)
    resto = 0.0
    for m in meses:
        parte_mes = uteis[m] / soma_uteis if soma_uteis else 1.0 / len(meses)
        for a, w in pesos.items():
            if (a, m) not in memo:
                memo[(a, m)] = datas(cal, regras.get(a), m, fim_do_mes(m), regiao)
            ds = memo[(a, m)]
            if not ds:
                resto += parte_mes * w / total
                continue
            for d in ds:
                eventos[d] += parte_mes * w / (len(ds) * total)
                contagem[d] += 1
    sem_dia = sum(1 for a in pesos if not regras.get(a, {}).get("dias"))
    return Plano(eventos, contagem, resto, len(pesos), sem_dia)


def sugestao(notas: dict[dt.date, float]) -> dict | None:
    """O dia de faturamento que as notas de uma área mostram: {data: valor faturado} das semanas observadas. Devolve os
    dias da semana com PARTE_DO_DIA do valor ou mais (sem nenhum, o maior), a parte de cada um e a data da última nota
    num desses dias (serve de referência para a área quinzenal). Só uma sugestão: quem decide é o administrador."""
    por_dia: dict[int, float] = defaultdict(float)
    for d, v in notas.items():
        if v > 0 and d.isoweekday() in DIAS_ISO:
            por_dia[d.isoweekday()] += v
    total = sum(por_dia.values())
    if not total:
        return None
    fortes = sorted(k for k, v in por_dia.items() if v / total >= PARTE_DO_DIA) or [max(por_dia, key=por_dia.get)]
    ultima = max((d for d, v in notas.items() if v > 0 and d.isoweekday() in fortes), default=None)
    return {"dias": fortes, "partes": {str(k): round(v / total, 4) for k, v in sorted(por_dia.items())},
            "ultima": ultima.isoformat() if ultima else None}
