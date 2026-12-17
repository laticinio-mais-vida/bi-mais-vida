"""Dias úteis por região (ES e BA), descontando feriados.

Dia útil:
- cada dia tem um peso de 0 a 1 em cada região: 1 = dia normal, 0 = não conta, valor no meio = parte do dia (0,5 =
  meio expediente). Os "dias úteis" de um mês são a soma dos pesos, por isso podem ter casa decimal;
- o peso de um dia sai da primeira regra que servir, nesta ordem: o extra lançado em Configurações para a data e a
  região; domingo = 0; feriado automático da região = 0; sábado = o peso do sábado da região; qualquer outro dia = 1;
- dias úteis que já passaram = a soma dos pesos do dia 1º até a data de referência, inclusive; ritmo = esse número ÷
  os dias úteis do mês; dias úteis restantes = dias úteis do mês − os que já passaram;
- o mês está fechado quando a data de referência é o último dia do mês ou depois, futuro quando ela é anterior ao
  dia 1º e aberto entre os dois;
- "último dia útil antes de um dia": o dia anterior mais próximo com peso > 0 (o de meio expediente conta).

Feriados e extras:
- os feriados automáticos foram conferidos com as vendas de 2025 e 2026 (dias sem venda na região);
- os dois estados param no Carnaval (terça), na Sexta-feira Santa e nos feriados nacionais: 1º de janeiro,
  Tiradentes (21/4), Dia do Trabalho (1º/5), Independência (7/9), Nossa Senhora Aparecida (12/10), Finados (2/11),
  Proclamação da República (15/11), Consciência Negra (20/11, só de 2024 em diante) e Natal (25/12);
- só o ES para na segunda de Carnaval, na Segunda da Penha (8 dias depois do domingo de Páscoa) e em Corpus Christi;
- só a BA para no 2 de Julho;
- feriados locais, pontos facultativos e exceções entram como "extras" na página Configurações, para uma região ou
  para as duas (peso 0 = sem expediente, 0,5 = meio expediente, 1 = dia normal mesmo sendo feriado; o código aceita
  qualquer peso de 0 a 1). O extra vale por cima de tudo, inclusive de domingo e de feriado automático;
- sem nenhuma gravação em Configurações, não há extras.

Sábado:
- o peso do sábado é de cada região e muda em Configurações (de 0 a 1; a tela oferece 0, 0,5 e 1). O padrão é 0 no
  ES e na BA: o sábado não conta como dia útil;
- sábado que cai num feriado automático fica com peso 0, e um extra na data vale por cima do peso do sábado.
"""
from __future__ import annotations

import calendar
import datetime as dt
from functools import lru_cache

REGIOES = ("ES", "BA")
UM_DIA = dt.timedelta(days=1)


def pascoa(ano: int) -> dt.date:
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(ano, mes, dia)


@lru_cache(maxsize=None)
def feriados_automaticos(ano: int) -> tuple[tuple[dt.date, str, frozenset], ...]:
    """(data, nome, regiões que param) de cada feriado automático do ano."""
    p = pascoa(ano)
    ambos = frozenset(REGIOES)
    lista = [
        (dt.date(ano, 1, 1), "Confraternização Universal", ambos),
        (p - dt.timedelta(days=48), "Carnaval (segunda)", frozenset({"ES"})),
        (p - dt.timedelta(days=47), "Carnaval (terça)", ambos),
        (p - dt.timedelta(days=2), "Sexta-feira Santa", ambos),
        (p + dt.timedelta(days=8), "Nossa Senhora da Penha", frozenset({"ES"})),
        (dt.date(ano, 4, 21), "Tiradentes", ambos),
        (dt.date(ano, 5, 1), "Dia do Trabalho", ambos),
        (p + dt.timedelta(days=60), "Corpus Christi", frozenset({"ES"})),
        (dt.date(ano, 7, 2), "Independência da Bahia", frozenset({"BA"})),
        (dt.date(ano, 9, 7), "Independência do Brasil", ambos),
        (dt.date(ano, 10, 12), "Nossa Senhora Aparecida", ambos),
        (dt.date(ano, 11, 2), "Finados", ambos),
        (dt.date(ano, 11, 15), "Proclamação da República", ambos),
        (dt.date(ano, 12, 25), "Natal", ambos),
    ]
    if ano >= 2024:
        lista.append((dt.date(ano, 11, 20), "Consciência Negra", ambos))
    return tuple(sorted(lista))


class Calendario:
    def __init__(self, extras: list[dict] | None = None, peso_sabado: dict[str, float] | None = None):
        # extras: [{"data": "2026-12-24", "regiao": "TODAS"|"ES"|"BA", "peso": 0.5, "descricao": "..."}]
        self.extras: dict[tuple[dt.date, str], tuple[float, str]] = {}
        for e in extras or []:
            data = dt.date.fromisoformat(str(e["data"]))
            regioes = REGIOES if e.get("regiao", "TODAS") == "TODAS" else (e["regiao"],)
            for r in regioes:
                self.extras[(data, r)] = (float(e.get("peso", 0)), e.get("descricao") or "Feriado local")
        self.peso_sabado = {r: float((peso_sabado or {}).get(r, 0)) for r in REGIOES}

    def _feriado(self, dia: dt.date, regiao: str) -> str | None:
        for data, nome, regioes in feriados_automaticos(dia.year):
            if data == dia and regiao in regioes:
                return nome
        return None

    def dia(self, dia: dt.date, regiao: str) -> dict:
        """Peso do dia (0 a 1) e o motivo, para a região."""
        if (dia, regiao) in self.extras:
            peso, descricao = self.extras[(dia, regiao)]
            tipo = "util" if peso >= 1 else ("meio" if peso > 0 else "feriado")
            return {"peso": peso, "tipo": tipo, "motivo": descricao}
        if dia.weekday() == 6:
            return {"peso": 0.0, "tipo": "fds", "motivo": "Domingo"}
        nome = self._feriado(dia, regiao)
        if nome:
            return {"peso": 0.0, "tipo": "feriado", "motivo": nome}
        if dia.weekday() == 5:
            peso = self.peso_sabado[regiao]
            return {"peso": peso, "tipo": "sabado" if peso else "fds", "motivo": "Sábado"}
        return {"peso": 1.0, "tipo": "util", "motivo": None}

    def dia_util_antes(self, dia: dt.date, regiao: str) -> dt.date:
        """O último dia útil (peso acima de 0) da região antes de `dia`."""
        d = dia - UM_DIA
        for _ in range(60):
            if self.dia(d, regiao)["peso"] > 0:
                break
            d -= UM_DIA
        return d

    def dias_uteis(self, ano: int, mes: int, regiao: str) -> list[dt.date]:
        """Os dias úteis (peso acima de 0) do mês, em ordem; guardados, porque a agenda pergunta dia a dia."""
        memo = self.__dict__.setdefault("_uteis", {})
        if (ano, mes, regiao) not in memo:
            memo[(ano, mes, regiao)] = [d["data"] for d in self.dias_do_mes(ano, mes, regiao) if d["peso"] > 0]
        return memo[(ano, mes, regiao)]

    def dias_do_mes(self, ano: int, mes: int, regiao: str) -> list[dict]:
        _, n = calendar.monthrange(ano, mes)
        return [{"data": dt.date(ano, mes, d), **self.dia(dt.date(ano, mes, d), regiao)} for d in range(1, n + 1)]

    def resumo(self, ano: int, mes: int, regiao: str, data_ref: dt.date) -> dict:
        """Dias úteis do mês, quantos já passaram até `data_ref` (inclusive) e o ritmo esperado."""
        dias = self.dias_do_mes(ano, mes, regiao)
        total = sum(d["peso"] for d in dias)
        decorridos = sum(d["peso"] for d in dias if d["data"] <= data_ref)
        inicio, fim = dias[0]["data"], dias[-1]["data"]
        situacao = "fechado" if data_ref >= fim else ("futuro" if data_ref < inicio else "aberto")
        return {
            "regiao": regiao,
            "dias_uteis": total,
            "dias_decorridos": decorridos,
            "dias_restantes": total - decorridos,
            "ritmo": (decorridos / total) if total else 0.0,
            "situacao": situacao,
            "dias": [{**d, "data": d["data"].isoformat(), "passou": d["data"] <= data_ref} for d in dias],
        }

    def ritmo_ate(self, ano: int, mes: int, regiao: str) -> list[tuple[dt.date, float]]:
        """Fração acumulada de dias úteis em cada dia do mês (para a linha de ritmo ideal)."""
        dias = self.dias_do_mes(ano, mes, regiao)
        total = sum(d["peso"] for d in dias) or 1.0
        acumulado, saida = 0.0, []
        for d in dias:
            acumulado += d["peso"]
            saida.append((d["data"], acumulado / total))
        return saida


def feriados_do_ano(ano: int) -> list[dict]:
    return [{"data": d.isoformat(), "nome": n, "regioes": sorted(r)} for d, n, r in feriados_automaticos(ano)]
