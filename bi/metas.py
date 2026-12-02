"""Cálculo das visões de metas (equivalentes às páginas Metas ES, BA, Edir, Outras Linhas ES e Produtos BA, mais a
Produtos ES, que o Power BI não tinha: a meta de volume por produto dos vendedores do ES).

Regras (as mesmas do Power BI, com os parâmetros vindos da página Configurações):
- venda válida: VENDAS.DATACANCELAMENTO nula; conta pelo vendedor e pela data da venda;
- devolução que desconta: item com motivo marcado em Configurações; conta pelo vendedor e pela data de
  ENTRADA da devolução;
- faturamento = mussarela + outras linhas (produtos marcados como "não conta" ficam fora de tudo);
- clientes = clientes distintos com venda válida no mês (o total não repete cliente atendido por dois vendedores);
- ritmo esperado = dias úteis já passados / dias úteis do mês, contando até o último dia útil antes do dia da cópia
  do banco (a cópia da manhã ainda não tem as vendas do dia, ou só as primeiras notas), sem passar do último dia com
  venda. As vendas do dia da cópia entram no realizado, mas o dia só conta no ritmo na cópia do dia seguinte.

Com vários meses escolhidos no filtro, metas e realizados somam os meses (como uma segmentação do Power BI),
clientes somam os atendidos de cada mês (a meta de clientes é mensal) e o ritmo junta os dias úteis de todos.
"""
from __future__ import annotations

import calendar
import datetime as dt
import re
from collections import defaultdict

from .cache import Cache
from .calendario import Calendario, feriados_do_ano
from .configuracao import VISOES, Configuracao, Regras
from .planilhas import PlanilhaMonitorada

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]
_SIGLAS = {"ES", "BA", "PS", "TX", "EU", "ITM", "R13"}


def nome_bonito(nome: str) -> str:
    """'RICARDO - EU' -> 'Ricardo - EU'; 'JOSE CARLOS' -> 'Jose Carlos'."""
    partes = re.split(r"(\s+|-|\(|\))", nome.strip())
    return "".join(p if p.upper() in _SIGLAS else p.capitalize() for p in partes)


def nome_vendedor(nome) -> str:
    """O nome do vendedor como está no cadastro do ERP ("RICARDO ES", "THAIS - CENTRAL"), só sem os espaços repetidos.
    É o nome do vendedor em todo o painel (Calculadora.nomes_vendedores)."""
    return " ".join(str(nome or "").replace("\xa0", " ").split())


def _div(a: float, b: float) -> float | None:
    return a / b if b else None


def _em_lista(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def _fim_do_mes(mes: dt.date) -> dt.date:
    return mes.replace(day=calendar.monthrange(mes.year, mes.month)[1])


def _seguidos(a: dt.date, b: dt.date) -> bool:
    return (b.year * 12 + b.month) - (a.year * 12 + a.month) == 1


def rotulo_periodo(meses: list[dt.date]) -> str:
    """'Outubro de 2026', 'Janeiro a outubro de 2026', 'Setembro e novembro de 2026'..."""
    nome = lambda m: MESES[m.month - 1]  # noqa: E731
    a, b = meses[0], meses[-1]
    if len(meses) == 1:
        texto = f"{nome(a)} de {a.year}"
    elif all(_seguidos(x, y) for x, y in zip(meses, meses[1:])):
        texto = f"{nome(a)} a {nome(b)} de {a.year}" if a.year == b.year else f"{nome(a)} de {a.year} a {nome(b)} de {b.year}"
    elif len(meses) <= 6:
        anos = sorted({m.year for m in meses})
        texto = ", ".join(f"{_em_lista([nome(m) for m in meses if m.year == ano])} de {ano}" for ano in anos)
    else:
        texto = f"{len(meses)} meses entre {nome(a)[:3]}/{a.year} e {nome(b)[:3]}/{b.year}"
    return texto[0].upper() + texto[1:]


def filtro_meses(meses: list[dt.date]) -> tuple[str, list]:
    """Trecho SQL "data nos meses escolhidos", juntando meses seguidos num intervalo só."""
    faixas = []
    for m in meses:
        if faixas and _seguidos(faixas[-1][2], m):
            faixas[-1][1], faixas[-1][2] = _fim_do_mes(m), m
        else:
            faixas.append([m, _fim_do_mes(m), m])
    return "(" + " OR ".join("data BETWEEN ? AND ?" for _ in faixas) + ")", [d for f in faixas for d in f[:2]]


def status(realizado: float, meta: float, ritmo: float, situacao: str) -> str:
    if not meta:
        return "sem_meta"
    pct = realizado / meta
    if pct >= 1:
        return "batida"
    alvo = 1.0 if situacao == "fechado" else ritmo
    if situacao == "futuro" or pct >= alvo:
        return "no_ritmo"
    if pct >= alvo * 0.9:
        return "atencao"
    return "abaixo"


def indicador(realizado: float, meta: float, cal: dict) -> dict:
    """Bloco padrão de um indicador: meta, realizado, %, status, projeção e quanto falta por dia útil."""
    situacao, ritmo = cal["situacao"], cal["ritmo"]
    projecao = None
    if situacao == "aberto" and cal["dias_decorridos"] > 0:
        projecao = realizado / cal["dias_decorridos"] * cal["dias_uteis"]
    elif situacao == "fechado":
        projecao = realizado
    falta = max(meta - realizado, 0.0) if meta else None
    por_dia = (falta / cal["dias_restantes"]) if (falta and situacao != "fechado" and cal["dias_restantes"] > 0) else None
    return {
        "meta": meta,
        "realizado": realizado,
        "pct": _div(realizado, meta),
        "status": status(realizado, meta, ritmo, situacao),
        "projecao": projecao,
        "projecao_pct": _div(projecao, meta) if projecao is not None else None,
        "falta": falta,
        "falta_por_dia": por_dia,
        "esperado": meta * (1.0 if situacao == "fechado" else ritmo) if meta else None,
    }


class Calculadora:
    def __init__(self, cache: Cache, metas: PlanilhaMonitorada, metas_produtos: PlanilhaMonitorada,
                 configuracao: Configuracao):
        self.cache = cache
        self.metas = metas
        self.metas_produtos = metas_produtos
        self.configuracao = configuracao
        # A meta de venda do dia (a expectativa diária do painel de desempenho, Gestao.expectativa_do_dia): (vendedores,
        # meses) -> {vendedor: {"dia", "meta", "meta_mus", "meta_out", ...}} ou None (não se aplica). Ligada pelo
        # app.py; sem ela, as visões ficam com o "necessário por dia útil" de antes.
        self.expectativa = None

    # --- apoio ---------------------------------------------------------------------------
    def regras(self) -> Regras:
        sup = {}
        if self.cache.pronto():
            sup = {v: s for v, s in self.cache.consulta("SELECT id, id_supervisor FROM vendedores")}
        return Regras(self.configuracao.atual(), sup)

    def calendario(self, regras: Regras) -> Calendario:
        cal = regras.cfg["calendario"]
        return Calendario(cal["extras"], cal["sabado"])

    def nomes_erp(self) -> dict[int, str]:
        return dict(self.cache.consulta("SELECT id, nome FROM vendedores"))

    def nomes_vendedores(self) -> dict[int, str]:
        """{código: nome} de todo o painel: o nome do cadastro do ERP (nome_vendedor). Só quem não está no cadastro (um
        vendedor apagado do ERP) fica com o nome da planilha de metas do mês mais recente."""
        nomes: dict[int, str] = {}
        ultimo: dict[int, dt.date] = {}
        for m in self.metas.dados() + self.metas_produtos.dados():
            vid = m["id_vendedor"]
            if (vid not in ultimo or m["mes"] >= ultimo[vid]) and nome_vendedor(m["vendedor"]):
                ultimo[vid], nomes[vid] = m["mes"], nome_vendedor(m["vendedor"])
        nomes.update({vid: n for vid, nome in self.nomes_erp().items() if (n := nome_vendedor(nome))})
        return nomes

    def avisos(self) -> list[str]:
        return [a for a in (self.metas.aviso, self.metas_produtos.aviso) if a]

    def opcoes(self) -> dict:
        meses = sorted({m["mes"] for m in self.metas.dados()} | {m["mes"] for m in self.metas_produtos.dados()})
        data_ref = self.cache.data_ref() if self.cache.pronto() else None
        padrao = None
        if data_ref and data_ref.replace(day=1) in meses:
            padrao = data_ref.replace(day=1)
        elif meses:
            padrao = meses[-1]
        # Nas abas de produtos, só os meses com meta de produto de algum vendedor da aba (o ES só tem alguns).
        regras = self.regras()
        meses_produtos = {k: sorted({m["mes"] for m in self.metas_produtos.dados()
                                     if regras.grupo_vendedor(m["id_vendedor"]) in v["grupos"]})
                          for k, v in VISOES.items() if v["tipo"] == "produtos"}
        return {
            "visoes": [{"id": k, "titulo": v["titulo"], "tipo": v["tipo"], "regiao": v["regiao"]} for k, v in VISOES.items()],
            "meses": [{"ano": m.year, "mes": m.month} for m in meses],
            "meses_produtos": {k: [{"ano": m.year, "mes": m.month} for m in lista] for k, lista in meses_produtos.items()},
            "padrao": {"ano": padrao.year, "mes": padrao.month} if padrao else None,
            "nomes_meses": MESES,
        }

    def _metas(self, regras: Regras, meses: set[dt.date], grupos: list[str]) -> dict[int, dict]:
        """Metas por vendedor nos meses escolhidos, para os grupos da visão (soma os meses e o ID repetido).
        O nome é o do cadastro do ERP (nomes_vendedores)."""
        saida: dict[int, dict] = {}
        nomes = self.nomes_vendedores()
        for m in self.metas.dados():
            vid = m["id_vendedor"]
            if m["mes"] not in meses or regras.grupo_vendedor(vid) not in grupos:
                continue
            atual = saida.setdefault(vid, {"nome": nomes.get(vid) or f"Vendedor {vid}",
                                           "fat": 0.0, "mus": 0.0, "out": 0.0, "cli": 0.0})
            atual["fat"] += m["meta_fat"]
            atual["mus"] += m["meta_mus"]
            atual["out"] += m["meta_out"]
            atual["cli"] += m["meta_cli"]
        return saida

    def _movimento(self, regras: Regras, ids: list[int], meses: list[dt.date], com_dias: bool = True):
        """Vendas e devoluções (que descontam) por vendedor/produto e por dia/produto, já com equivalências."""
        por_vendedor = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))  # vid -> pid -> [valor, qtd]
        por_dia = defaultdict(lambda: defaultdict(float))                     # data -> pid -> valor
        if not ids:
            return por_vendedor, por_dia
        marcas = ",".join("?" * len(ids))
        periodo, params = filtro_meses(meses)
        filtro = f"WHERE {periodo} AND id_vendedor IN ({marcas})"
        for vid, pid, valor, qtd in self.cache.consulta(
                f"SELECT id_vendedor, id_produto, SUM(valor), SUM(quantidade) FROM vendas_itens {filtro} GROUP BY 1, 2",
                [*params, *ids]):
            p = regras.produto(pid)
            por_vendedor[vid][p][0] += valor
            por_vendedor[vid][p][1] += qtd
        if com_dias:
            for d, pid, valor in self.cache.consulta(
                    f"SELECT data, id_produto, SUM(valor) FROM vendas_itens {filtro} GROUP BY 1, 2", [*params, *ids]):
                por_dia[d][regras.produto(pid)] += valor
        for d, vid, pid, motivo, cancelada, valor, qtd in self.cache.consulta(
                f"SELECT data, id_vendedor, id_produto, id_motivo, cancelada, SUM(valor), SUM(quantidade) "
                f"FROM devolucoes_itens {filtro} GROUP BY 1, 2, 3, 4, 5", [*params, *ids]):
            if motivo not in regras.motivos or (cancelada and regras.ignorar_canceladas):
                continue
            p = regras.produto(pid)
            por_vendedor[vid][p][0] -= valor
            por_vendedor[vid][p][1] -= qtd
            por_dia[d][p] -= valor
        return por_vendedor, por_dia

    def movimento_diario(self, regras: Regras, ids: list[int], inicio: dt.date, fim: dt.date,
                         por_mes: bool = False) -> dict[int, dict]:
        """Faturamento, mussarela e outras linhas de cada vendedor em cada dia entre inicio e fim, com as regras de
        _movimento (a venda pelo vendedor e pela data da nota, a devolução que desconta pela data de ENTRADA, os
        produtos "não conta" fora): {vendedor: {dia: {"fat", "mus", "out"}}}. É o realizado da página Metas dia a dia
        (o painel de desempenho da Gestão soma o período e o mês com ele). por_mes: a chave é o 1º de cada mês."""
        saida: dict[int, dict] = defaultdict(lambda: defaultdict(lambda: {"fat": 0.0, "mus": 0.0, "out": 0.0}))
        if not ids:
            return {}
        marcas = ",".join("?" * len(ids))
        data = "CAST(date_trunc('month', data) AS DATE)" if por_mes else "data"
        filtro = f"WHERE data BETWEEN ? AND ? AND id_vendedor IN ({marcas})"

        def somar(d, vid, pid, valor):
            grupo = regras.grupo_produto(regras.produto(pid))
            if grupo == "fora":
                return
            dia = saida[vid][d]
            dia["fat"] += valor
            dia["mus" if grupo == "mussarela" else "out"] += valor

        for d, vid, pid, valor in self.cache.consulta(
                f"SELECT {data}, id_vendedor, id_produto, SUM(valor) FROM vendas_itens {filtro} GROUP BY 1, 2, 3",
                [inicio, fim, *ids]):
            somar(d, vid, pid, valor)
        for d, vid, pid, motivo, cancelada, valor in self.cache.consulta(
                f"SELECT {data}, id_vendedor, id_produto, id_motivo, cancelada, SUM(valor) FROM devolucoes_itens {filtro} "
                f"GROUP BY 1, 2, 3, 4, 5", [inicio, fim, *ids]):
            if motivo not in regras.motivos or (cancelada and regras.ignorar_canceladas):
                continue
            somar(d, vid, pid, -valor)
        return {vid: dict(dias) for vid, dias in saida.items()}

    def _clientes(self, ids: list[int], meses: list[dt.date]) -> tuple[dict[int, int], int]:
        """Clientes distintos de cada mês, somados nos meses (a meta de clientes é mensal)."""
        if not ids:
            return {}, 0
        marcas = ",".join("?" * len(ids))
        periodo, params = filtro_meses(meses)
        filtro = f"WHERE {periodo} AND id_vendedor IN ({marcas})"
        por_vendedor: dict[int, int] = defaultdict(int)
        for vid, n in self.cache.consulta(
                f"SELECT id_vendedor, COUNT(DISTINCT id_cliente) FROM vendas_clientes {filtro} "
                f"GROUP BY id_vendedor, year(data), month(data)", [*params, *ids]):
            por_vendedor[vid] += n
        total = sum(n for (n,) in self.cache.consulta(
            f"SELECT COUNT(DISTINCT id_cliente) FROM vendas_clientes {filtro} GROUP BY year(data), month(data)",
            [*params, *ids]))
        return dict(por_vendedor), total

    def dia_do_ritmo(self, cal_obj: Calendario, regiao: str) -> dt.date:
        """Até que dia o ritmo conta: o último dia útil antes do dia da cópia do banco (na segunda de manhã, a sexta),
        sem passar do último dia com venda."""
        return min(self.cache.data_ref(), cal_obj.dia_util_antes(self.cache.dia_da_copia(), regiao))

    def _calendario_periodo(self, cal_obj: Calendario, meses: list[dt.date], regiao: str, data_ref: dt.date) -> dict:
        """Calendário dos meses escolhidos: dias úteis somados e ritmo = dias passados ÷ dias úteis de todos."""
        resumos = [cal_obj.resumo(m.year, m.month, regiao, data_ref) for m in meses]
        if len(resumos) == 1:
            cal = resumos[0]
        else:
            total = sum(r["dias_uteis"] for r in resumos)
            decorridos = sum(r["dias_decorridos"] for r in resumos)
            situacoes = {r["situacao"] for r in resumos}
            cal = {
                "regiao": regiao, "dias_uteis": total, "dias_decorridos": decorridos,
                "dias_restantes": total - decorridos, "ritmo": (decorridos / total) if total else 0.0,
                "situacao": situacoes.pop() if len(situacoes) == 1 else "aberto",
                "dias": [d for r in resumos for d in r["dias"]],
            }
        cal["meses"] = [{"ano": m.year, "mes": m.month, "dias_uteis": r["dias_uteis"],
                         "dias_decorridos": r["dias_decorridos"], "situacao": r["situacao"]}
                        for m, r in zip(meses, resumos)]
        return cal

    # --- visões --------------------------------------------------------------------------
    def visao(self, visao: str, periodos: list[tuple[int, int]], vendedores: list[int] | None = None,
              permitidos: set[int] | None = None) -> dict:
        """periodos: (ano, mês) escolhidos no filtro; vendedores: filtro (None ou vazio = todos);
        permitidos: vendedores que o usuário pode ver (None = todos). Os totais somam só esses."""
        meses = self._meses_da_visao(visao, periodos)
        info = VISOES[visao]
        regras = self.regras()
        cal_obj = self.calendario(regras)
        data_ref = self.cache.data_ref()
        ritmo_ate = self.dia_do_ritmo(cal_obj, info["regiao"])
        cal = self._calendario_periodo(cal_obj, meses, info["regiao"], ritmo_ate)
        cal["ritmo_ate"] = ritmo_ate.isoformat()
        fim = _fim_do_mes(meses[-1])
        arquivo = meses[0].strftime("%Y-%m") + ("" if len(meses) == 1 else "-a-" + meses[-1].strftime("%Y-%m"))
        base = {
            "visao": {"id": visao, **info},
            "periodo": {"meses": [{"ano": m.year, "mes": m.month} for m in meses], "inicio": meses[0].isoformat(),
                        "fim": fim.isoformat(), "rotulo": rotulo_periodo(meses), "arquivo": arquivo},
            "data_ref": data_ref.isoformat(),
            "calendario": cal,
            "avisos": self.avisos(),
        }
        filtro = set(vendedores) if vendedores else None
        if info["tipo"] == "produtos":
            return {**base, **self._visao_produtos(regras, info, meses, cal, filtro, permitidos)}
        return {**base, **self._visao_vendedores(regras, info, meses, cal, filtro, permitidos)}

    def _meses_da_visao(self, visao: str, periodos: list[tuple[int, int]]) -> list[dt.date]:
        """Confere a visão e os (ano, mês) do filtro e devolve o 1º dia de cada mês, em ordem."""
        if visao not in VISOES:
            raise ValueError(f"visão desconhecida: {visao}")
        if not self.cache.pronto():
            raise RuntimeError("os dados ainda estão sendo preparados")
        meses = sorted({dt.date(int(a), int(m), 1) for a, m in periodos})
        if not meses:
            raise ValueError("escolha ao menos um mês")
        if len(meses) > 60:
            raise ValueError("escolha no máximo 60 meses")
        return meses

    def _vendedores_com_meta(self, regras, info, meses, filtro, permitidos) -> tuple[dict[int, dict], dict[int, dict]]:
        """As metas dos vendedores da aba com meta nos meses: (os do acesso, para o filtro de vendedores da página; os
        que a página mostra, que são esses com o filtro aplicado)."""
        metas = self._metas(regras, set(meses), info["grupos"])
        if permitidos is not None:
            metas = {k: v for k, v in metas.items() if k in permitidos}
        mostrados = metas if filtro is None else {k: v for k, v in metas.items() if k in filtro}
        return metas, mostrados

    def vendedores_da_visao(self, visao: str, periodos: list[tuple[int, int]], vendedores: list[int] | None = None,
                            permitidos: set[int] | None = None) -> dict:
        """Os vendedores que uma aba de vendedores (Metas ES, BA, Edir) mostra com estes filtros, com o nome da página, e
        os meses: as listas de clientes dos cards (bi/metas_clientes.py) usam os mesmos vendedores dos números."""
        meses = self._meses_da_visao(visao, periodos)
        info = VISOES[visao]
        if info["tipo"] != "faturamento":
            raise ValueError("as listas de clientes são só das abas Metas ES, Metas BA e Metas Edir")
        _, metas = self._vendedores_com_meta(self.regras(), info, meses, set(vendedores) if vendedores else None,
                                             permitidos)
        return {"meses": meses, "rotulo": rotulo_periodo(meses),
                "vendedores": {vid: m["nome"] for vid, m in metas.items()}}

    def _visao_vendedores(self, regras, info, meses, cal, filtro, permitidos):
        do_acesso, metas = self._vendedores_com_meta(regras, info, meses, filtro, permitidos)
        lista = sorted(({"id": vid, "nome": m["nome"]} for vid, m in do_acesso.items()), key=lambda x: x["nome"])
        ids = sorted(metas)
        mov, por_dia = self._movimento(regras, ids, meses)
        cli_vend, cli_total = self._clientes(ids, meses)
        categorias = regras.categorias

        def soma(produtos: dict) -> dict:
            r = {"fat": 0.0, "mus": 0.0, "out": 0.0, "cat": {c: 0.0 for c in categorias}, "demais": 0.0}
            for pid, (valor, _qtd) in produtos.items():
                grupo = regras.grupo_produto(pid)
                if grupo == "fora":
                    continue
                r["fat"] += valor
                if grupo == "mussarela":
                    r["mus"] += valor
                else:
                    r["out"] += valor
                    cat = regras.categoria(pid)
                    if cat in r["cat"]:
                        r["cat"][cat] += valor
                    else:
                        r["demais"] += valor
            return r

        linhas = []
        tot_meta = {"fat": 0.0, "mus": 0.0, "out": 0.0, "cli": 0.0}
        tot = {"fat": 0.0, "mus": 0.0, "out": 0.0, "cat": {c: 0.0 for c in categorias}, "demais": 0.0}
        for vid in ids:
            m = metas[vid]
            s = soma(mov.get(vid, {}))
            clientes = cli_vend.get(vid, 0)
            for k in ("fat", "mus", "out", "cli"):
                tot_meta[k] += m[k]
            for k in ("fat", "mus", "out", "demais"):
                tot[k] += s[k]
            for c in categorias:
                tot["cat"][c] += s["cat"][c]
            linhas.append({
                "id": vid,
                "nome": m["nome"],
                "faturamento": indicador(s["fat"], m["fat"], cal),
                "mussarela": indicador(s["mus"], m["mus"], cal),
                "outras": indicador(s["out"], m["out"], cal),
                "clientes": indicador(clientes, m["cli"], cal),
                "venda_media": {"meta": _div(m["fat"], m["cli"]), "realizado": _div(s["fat"], clientes),
                                "pct": _div(_div(s["fat"], clientes) or 0, _div(m["fat"], m["cli"]) or 0)},
                "categorias": s["cat"],
                "demais": s["demais"],
            })
        indicadores = {
            "faturamento": indicador(tot["fat"], tot_meta["fat"], cal),
            "mussarela": indicador(tot["mus"], tot_meta["mus"], cal),
            "outras": indicador(tot["out"], tot_meta["out"], cal),
            "clientes": indicador(cli_total, tot_meta["cli"], cal),
            "venda_media": {"meta": _div(tot_meta["fat"], tot_meta["cli"]), "realizado": _div(tot["fat"], cli_total),
                            "pct": _div(_div(tot["fat"], cli_total) or 0, _div(tot_meta["fat"], tot_meta["cli"]) or 0)},
        }
        self._meta_do_dia(ids, meses, cal, linhas, indicadores)
        contagem = defaultdict(int)
        chave = "outras" if info["tipo"] == "outras" else "faturamento"
        for linha in linhas:
            contagem[linha[chave]["status"]] += 1

        # Série diária acumulada para a "corrida da meta" (com vários meses, um seguido do outro)
        peso_total = sum(x["peso"] for x in cal["dias"]) or 1.0
        diario, acum, peso_acum = [], {"fat": 0.0, "mus": 0.0, "out": 0.0}, 0.0
        for x in cal["dias"]:
            d = dt.date.fromisoformat(x["data"])
            dia = {"fat": 0.0, "mus": 0.0, "out": 0.0}
            for pid, valor in por_dia.get(d, {}).items():
                grupo = regras.grupo_produto(pid)
                if grupo == "fora":
                    continue
                dia["fat"] += valor
                dia["mus" if grupo == "mussarela" else "out"] += valor
            for k in acum:
                acum[k] += dia[k]
            peso_acum += x["peso"]
            passou = x["passou"]
            diario.append({
                "data": x["data"],
                "ritmo": peso_acum / peso_total,
                "fat": round(dia["fat"], 2) if passou else None,
                "fat_acum": round(acum["fat"], 2) if passou else None,
                "mus_acum": round(acum["mus"], 2) if passou else None,
                "out_acum": round(acum["out"], 2) if passou else None,
            })

        return {
            "vendedores": lista,
            "selecionados": sorted(filtro) if filtro else [],
            "indicadores": indicadores,
            "linhas": linhas,
            "contagem_status": dict(contagem),
            "categorias": {"lista": categorias, "total": tot["cat"], "demais": tot["demais"]},
            "diario": diario,
        }

    def _meta_do_dia(self, ids: list[int], meses: list[dt.date], cal: dict, linhas: list[dict], indicadores: dict) -> None:
        """No mês de hoje (aberto), troca o "necessário por dia útil" de faturamento, mussarela e outras pela meta de
        venda do dia (a expectativa diária): meta_dia e meta_dia_data em cada vendedor e no total (a soma dos
        vendedores). Os clientes seguem com a conta de antes. Sem a expectativa ligada (ou sem dar para calcular),
        nada muda."""
        if self.expectativa is None or cal["situacao"] == "fechado" or not ids:
            return
        exp = self.expectativa(ids, meses)
        if exp is None:
            return
        campos = (("faturamento", "meta"), ("mussarela", "meta_mus"), ("outras", "meta_out"))
        dias = sorted({e["dia"] for e in exp.values()})
        for linha in linhas:
            e = exp.get(linha["id"])
            for k, campo in campos:
                linha[k]["falta_por_dia"] = None
                linha[k]["meta_dia"] = e[campo] if e else None
                linha[k]["meta_dia_data"] = e["dia"] if e else None
        for k, campo in campos:
            valores = [e[campo] for e in exp.values() if e[campo] is not None]
            indicadores[k]["falta_por_dia"] = None
            indicadores[k]["meta_dia"] = sum(valores) if valores else None
            indicadores[k]["meta_dia_data"] = dias[0] if len(dias) == 1 else None

    def _visao_produtos(self, regras, info, meses, cal, filtro, permitidos):
        nomes = self.nomes_vendedores()
        metas_prod = defaultdict(lambda: defaultdict(float))  # pid -> vid -> meta
        escolhidos = set(meses)
        for m in self.metas_produtos.dados():
            if m["mes"] not in escolhidos or regras.grupo_vendedor(m["id_vendedor"]) not in info["grupos"]:
                continue
            metas_prod[regras.produto(m["id_produto"])][m["id_vendedor"]] += m["meta_volume"]
        todos_ids = sorted({vid for por_v in metas_prod.values() for vid in por_v
                            if permitidos is None or vid in permitidos})
        lista = sorted(({"id": vid, "nome": nomes.get(vid) or f"Vendedor {vid}"} for vid in todos_ids),
                       key=lambda x: x["nome"])
        ids = [v for v in todos_ids if filtro is None or v in filtro]
        mov, _ = self._movimento(regras, ids, meses, com_dias=False)
        produtos_info = {}
        pids = set(metas_prod)
        for vid in ids:
            pids |= {p for p, (_v, q) in mov.get(vid, {}).items() if abs(q) > 1e-9 and regras.grupo_produto(p) != "fora"}
        if pids:
            marcas = ",".join("?" * len(pids))
            produtos_info = {r[0]: r[1:] for r in self.cache.consulta(
                f"SELECT id, nome, unidade, linha FROM produtos WHERE id IN ({marcas})", sorted(pids))}

        linhas = []
        for pid in pids:
            por_vendedor = {}
            meta_t = real_t = 0.0
            tem_meta = False
            for vid in ids:
                meta = metas_prod.get(pid, {}).get(vid)
                real = mov.get(vid, {}).get(pid, [0.0, 0.0])[1]
                if meta is None and abs(real) < 1e-9:
                    continue
                tem_meta = tem_meta or meta is not None
                ind = indicador(real, meta or 0.0, cal)
                por_vendedor[str(vid)] = ind
                meta_t += meta or 0.0
                real_t += real
            if not por_vendedor:
                continue
            nome, unidade, linha = produtos_info.get(pid, (f"Produto {pid}", "", ""))
            linhas.append({
                "id": pid, "nome": nome, "unidade": unidade or "", "linha": linha or "",
                "grupo": regras.grupo_produto(pid), "categoria": regras.categoria(pid),
                "tem_meta": tem_meta, "total": indicador(real_t, meta_t, cal), "por_vendedor": por_vendedor,
            })
        linhas.sort(key=lambda r: (not r["tem_meta"], -(r["total"]["meta"] or 0), r["nome"]))
        com_meta = [r for r in linhas if r["tem_meta"] and r["total"]["meta"]]
        contagem = defaultdict(int)
        for r in com_meta:
            contagem[r["total"]["status"]] += 1
        resumo_vend = []
        for v in lista:
            if v["id"] not in ids:
                continue
            celulas = [r["por_vendedor"].get(str(v["id"])) for r in com_meta]
            celulas = [c for c in celulas if c and c["meta"]]
            resumo_vend.append({
                **v,
                "produtos": len(celulas),
                "batidas": sum(1 for c in celulas if c["status"] == "batida"),
                "no_ritmo": sum(1 for c in celulas if c["status"] in ("batida", "no_ritmo")),
                "atencao": sum(1 for c in celulas if c["status"] == "atencao"),
                "atingimento": _div(sum(min(c["pct"] or 0, 1.5) for c in celulas), len(celulas)),
            })
        return {
            "vendedores": lista,
            "selecionados": sorted(filtro) if filtro else [],
            "colunas": [v for v in lista if v["id"] in ids],
            "produtos": linhas,
            "resumo_vendedores": resumo_vend,
            "indicadores": {
                "produtos": len(com_meta),
                "batidas": contagem.get("batida", 0),
                "no_ritmo": contagem.get("batida", 0) + contagem.get("no_ritmo", 0),
                "atencao": contagem.get("atencao", 0),
                "abaixo": contagem.get("abaixo", 0),
                "sem_meta": sum(1 for r in linhas if not r["tem_meta"]),
                "atingimento": _div(sum(min(r["total"]["pct"] or 0, 1.5) for r in com_meta), len(com_meta)),
            },
        }

    # --- catálogos para a página Configurações ---------------------------------------------
    def catalogo(self) -> dict:
        regras = self.regras()
        hoje = self.cache.data_ref() or dt.date.today()
        desde = (hoje.replace(day=1) - dt.timedelta(days=365)).replace(day=1)
        vendidos = {pid: (v, q) for pid, v, q in self.cache.consulta(
            "SELECT id_produto, SUM(valor), SUM(quantidade) FROM vendas_itens WHERE data >= ? GROUP BY 1", [desde])}
        ids = set(vendidos) | {int(k) for k in regras.cfg["produtos"]} | {m["id_produto"] for m in self.metas_produtos.dados()}
        ids -= set(regras.equivalentes)  # produtos substituídos aparecem pelo equivalente
        produtos = []
        if ids:
            marcas = ",".join("?" * len(ids))
            for pid, nome, id_linha, linha, unidade, inativo in self.cache.consulta(
                    f"SELECT id, nome, id_linha, linha, unidade, inativo FROM produtos WHERE id IN ({marcas})", sorted(ids)):
                v, q = vendidos.get(pid, (0.0, 0.0))
                for antigo, novo in regras.equivalentes.items():
                    if novo == pid and antigo in vendidos:
                        v += vendidos[antigo][0]
                        q += vendidos[antigo][1]
                regra = regras.cfg["produtos"].get(str(pid))
                produtos.append({
                    "id": pid, "nome": nome, "id_linha": id_linha, "linha": linha or "", "unidade": unidade or "",
                    "inativo": bool(inativo), "vendido_12m": round(v, 2), "quantidade_12m": round(q, 2),
                    "grupo": regras.grupo_produto(pid), "categoria": regras.categoria(pid),
                    "configurado": regra is not None,
                })
        produtos.sort(key=lambda p: -p["vendido_12m"])

        valores_motivo = {m: (v, n) for m, v, n in self.cache.consulta(
            "SELECT id_motivo, SUM(valor), COUNT(*) FROM devolucoes_itens WHERE data >= ? AND NOT cancelada GROUP BY 1", [desde])}
        motivos = [{"id": mid, "nome": nome, "valor_12m": round(valores_motivo.get(mid, (0, 0))[0], 2)}
                   for mid, nome in sorted(self.cache.consulta("SELECT id, nome FROM motivos"))]
        return {"produtos": produtos, "vendedores": self.vendedores_catalogo(regras), "motivos": motivos,
                "desde": desde.isoformat()}

    def vendedores_catalogo(self, regras: Regras | None = None) -> list[dict]:
        """Vendedores das planilhas de metas com o cadastro do ERP; os sem meta há mais de 2 meses vão para o fim."""
        regras = regras or self.regras()
        hoje = self.cache.data_ref() or dt.date.today()
        nomes_erp = {r[0]: r[1:] for r in self.cache.consulta("SELECT id, nome, id_supervisor, supervisor, inativo FROM vendedores")}
        nomes = self.nomes_vendedores()
        ultimos: dict[int, dt.date] = {}
        for m in self.metas.dados() + self.metas_produtos.dados():
            if m["id_vendedor"] not in ultimos or m["mes"] >= ultimos[m["id_vendedor"]]:
                ultimos[m["id_vendedor"]] = m["mes"]
        vendedores = []
        for vid, mes in ultimos.items():
            erp = nomes_erp.get(vid, ("", None, "", 0))
            vendedores.append({
                "id": vid, "nome": nomes.get(vid) or f"Vendedor {vid}", "nome_erp": erp[0], "supervisor": erp[2] or "",
                "inativo": bool(erp[3]), "ultimo_mes": mes.isoformat(), "grupo": regras.grupo_vendedor(vid),
                "configurado": vid in regras.vendedores,
            })
        vendedores.sort(key=lambda v: (v["ultimo_mes"] < (hoje.replace(day=1) - dt.timedelta(days=62)).isoformat(), v["nome"]))
        return vendedores

    def calendario_ano(self, ano: int, cfg: dict | None = None) -> dict:
        regras_cfg = cfg or self.configuracao.atual()
        cal = Calendario(regras_cfg["calendario"]["extras"], regras_cfg["calendario"]["sabado"])
        meses = []
        for mes in range(1, 13):
            meses.append({"mes": mes, **{r: sum(d["peso"] for d in cal.dias_do_mes(ano, mes, r)) for r in ("ES", "BA")}})
        return {"ano": ano, "feriados": feriados_do_ano(ano), "meses": meses}
