"""O custo pessoal de uma competência em Excel (XlsxWriter), no formato da planilha que o RH preenchia: uma aba por área,
com a coluna SETOR separando as pessoas dentro dela, o total no pé, e uma aba de resumo na frente.

As abas:
- visão "grupo" ("como a planilha"): uma aba por aba da planilha antiga (FILIAL ES, FAZENDA, CALDEIRA...); a coluna
  SETOR traz o setor do cadastro.
- visão "setor": o setor do cadastro decide a aba. O setor "FILIAL ES - LOGISTICA" vai para a aba "FILIAL ES", com
  "LOGISTICA" na coluna SETOR (a matriz e a filial da mesma empresa juntas, como na planilha antiga: uma aba só para a
  Filial ES). A empresa com poucos setores (até LIMITE_ABAS, como a Transportadora e a Fazenda) fica numa aba só.
- "Resumo": os números do mês e uma linha por aba (com o link para ela), o total de cada empresa (visão "setor") e o
  total geral; "À parte": os funcionários à parte e o pró-labore, fora do total geral.

Os valores vão como números; o total de cada aba é uma fórmula SUBTOTAL (respeita o filtro) já com o valor calculado.
As colunas sem nenhum valor no mês saem (as mesmas colunas em todas as abas). Os dados vêm prontos de
bi/custo_pessoal.py (CustoPessoal.tabela).
"""
from __future__ import annotations

import io
import re
from pathlib import Path

from .arquivos import EXCEL, _importar
from .custo_pessoal import COLUNAS, CONTA, SEM_SETOR, agrupar, somar

LOGO = Path(__file__).resolve().parent.parent / "web" / "img" / "logo-maisvida.png"
LIMITE_ABAS = 6  # a empresa com até tantos setores fica numa aba só (a Transportadora, a Fazenda)
REAIS = '_-"R$ "* #,##0.00_-;-"R$ "* #,##0.00_-;_-"R$ "* "-"??_-;_-@_-'  # o formato contábil da planilha antiga
PCT = "0.0%"
MOEDA = '"R$ "#,##0.00'
FONTE = "Calibri"
# as cores do Guia da Marca Mais Vida 2026 (as mesmas de web/css/app.css): o marinho nas faixas, o laranja no custo,
# o azul nas verbas e o verde nas provisões, cada bloco de colunas com um tom claro da sua cor
AZUL, AZUL_2, LARANJA = "#002E5D", "#0A4A86", "#F58220"
BLOCOS = {  # bloco: (título, cor do título, cor do cabeçalho das colunas)
    "id": ("IDENTIFICAÇÃO", AZUL, "#DDE6F0"),
    "verbas": ("VERBAS DA FOLHA", "#0090C8", "#DDF3FC"),
    "prov": ("PROVISÕES E ENCARGOS", "#2A9C46", "#E1F2E5"),
    "total": ("CUSTO", LARANJA, "#FFE7D1"),
    "fora": ("FORA DO CUSTO", "#7F7F7F", "#EDEDED"),
}
PROVISOES = ("ferias", "terco", "decimo", "inss", "fgts", "multa")
SEMPRE = {"salario", "total_verbas", *PROVISOES, "total", "encargos_pct"}  # ficam mesmo zeradas


def _mes(competencia: str) -> str:
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
             "novembro", "dezembro"]
    ano, mes = competencia.split("-")
    return f"{meses[int(mes) - 1]} de {ano}"


def nome_arquivo(competencia: str, visao: str) -> str:
    ano, mes = competencia.split("-")
    return f"Custo pessoal - {mes}-{ano}{' (como a planilha)' if visao == 'grupo' else ''}.xlsx"


class _Planilhas:
    """Os nomes das abas: no máximo 31 letras, sem os caracteres que o Excel recusa, e sem repetir."""

    def __init__(self):
        self.usados = set()

    def __call__(self, nome: str) -> str:
        base = re.sub(r"[\[\]:*?/\\']", "-", nome).strip()[:31] or "Planilha"
        n, saida = 2, base
        while saida.lower() in self.usados:
            sufixo = f" ({n})"
            saida, n = base[:31 - len(sufixo)] + sufixo, n + 1
        self.usados.add(saida.lower())
        return saida


def _empresa(unidade: str) -> str:
    return (unidade or "").split(" · ")[0]


def _setor_da_aba(setor: str) -> tuple[str, str]:
    """("FILIAL ES", "LOGISTICA") de "FILIAL ES - LOGISTICA"; o setor sem " - " é a aba e o setor ao mesmo tempo."""
    if " - " in setor:
        aba, resto = setor.split(" - ", 1)
        return aba.strip(), resto.strip()
    return setor, setor


def abas(d: dict, visao: str) -> list[dict]:
    """[{nome, empresa, linhas (com "setor_aba", o texto da coluna SETOR)}] na ordem das abas do Excel."""
    linhas = d["linhas"]
    if visao == "grupo":
        return [{"nome": g["nome"], "empresa": None,
                 "linhas": [{**x, "setor_aba": x.get("setor") or SEM_SETOR} for x in g["linhas"]]}
                for g in agrupar(linhas, "grupo")]
    por_empresa: dict[str, list[dict]] = {}
    for x in linhas:
        if not x.get("a_parte"):
            por_empresa.setdefault(_empresa(x["unidade"]), []).append(x)
    saida = []
    # a empresa com mais gente primeiro (a Laticínio), como na planilha
    for empresa, lista in sorted(por_empresa.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        setores = {x.get("setor") or SEM_SETOR for x in lista}
        if len(setores) <= LIMITE_ABAS:
            saida.append({"nome": empresa, "empresa": empresa,
                          "linhas": [{**x, "setor_aba": x.get("setor") or SEM_SETOR} for x in lista]})
            continue
        grupos: dict[str, list[dict]] = {}
        for x in lista:
            aba, setor = _setor_da_aba(x.get("setor") or SEM_SETOR)
            grupos.setdefault(aba, []).append({**x, "setor_aba": setor})
        for aba in sorted(grupos, key=lambda a: ((a == SEM_SETOR), a.casefold())):
            saida.append({"nome": aba, "empresa": empresa, "linhas": grupos[aba]})
    return saida


def documento(d: dict, visao: str) -> bytes:
    """O Excel da competência (d = CustoPessoal.tabela; visao = "setor" ou "grupo")."""
    if not d.get("linhas"):
        raise ValueError("não há extratos nesta competência para exportar")
    xlsxwriter = _importar(EXCEL)
    saida = io.BytesIO()
    wb = xlsxwriter.Workbook(saida, {"in_memory": True})
    wb.set_properties({"title": f"Custo pessoal de {_mes(d['competencia'])}", "author": "Painel Mais Vida"})
    est = _Estilos(wb)
    todas = d["linhas"] + (d.get("a_parte") or [])
    valores = [(k, t, _bloco(k)) for k, t, _ in COLUNAS] + [(k, t, _bloco(k)) for k, t in CONTA]
    valores = [c for c in valores if c[0] in SEMPRE or any(abs(x.get(c[0]) or 0) >= 0.005 for x in todas)]
    nome = _Planilhas()
    lista = abas(d, visao)
    for a in lista:
        a["planilha"] = nome(a["nome"])
    resumo = wb.add_worksheet(nome("Resumo"))
    for a in lista:
        sub = f"Custo pessoal de {_mes(d['competencia'])} · {len(a['linhas'])} pessoa(s)"
        if a["empresa"]:
            sub += f" · {a['empresa']}"
        _aba(wb.add_worksheet(a["planilha"]), est, a["nome"].upper(), sub, a["linhas"], valores)
    a_parte = None
    if d.get("a_parte") or d.get("pro_labore"):
        a_parte = nome("À parte")
        _a_parte(wb.add_worksheet(a_parte), est, d, valores)
    _resumo(resumo, est, d, lista, visao, a_parte)
    resumo.activate()
    wb.close()
    return saida.getvalue()


def _celula(linha: int, coluna: int) -> str:
    """A1 de (linha, coluna), contadas de 0."""
    nome, c = "", coluna + 1
    while c:
        c, r = divmod(c - 1, 26)
        nome = chr(65 + r) + nome
    return f"{nome}{linha + 1}"


def _bloco(k: str) -> str:
    if k in PROVISOES:
        return "prov"
    if k in ("total", "encargos_pct"):
        return "total"
    if k == "fora":
        return "fora"
    return "verbas"


class _Estilos:
    """Os formatos do documento, criados uma vez (o XlsxWriter guarda cada um)."""

    def __init__(self, wb):
        self.wb = wb
        self.cache = {}
        base = {"font_name": FONTE, "font_size": 10, "valign": "vcenter"}
        self.base = base
        self.titulo = wb.add_format({**base, "bold": True, "font_size": 16, "font_color": "#FFFFFF", "bg_color": AZUL,
                                     "indent": 1})
        self.sub = wb.add_format({**base, "italic": True, "font_color": "#44546A", "bg_color": "#EEF2F7", "indent": 1})
        self.faixa = wb.add_format({**base, "bg_color": LARANJA})
        self.nota = wb.add_format({**base, "italic": True, "font_color": "#595959"})
        self.link = wb.add_format({**base, "font_color": "#1F4E99", "underline": 1, "border": 1, "border_color": "#D9D9D9"})

    def f(self, **kw):
        """Um formato pelas opções (com a fonte e as bordas claras de sempre)."""
        chave = tuple(sorted(kw.items()))
        if chave not in self.cache:
            self.cache[chave] = self.wb.add_format({**self.base, "border": 1, "border_color": "#D9D9D9", **kw})
        return self.cache[chave]

    def bloco(self, b):
        t, cor, _ = BLOCOS[b]
        return self.f(bold=True, font_color="#FFFFFF", bg_color=cor, align="center", font_size=9, border_color=cor)

    def cab(self, b):
        return self.f(bold=True, bg_color=BLOCOS[b][2], align="center", text_wrap=True, font_color="#1F2937")

    def celula(self, k, zebra=False, topo=False, total=False):
        kw = {}
        if zebra:
            kw["bg_color"] = "#F6F8FB"
        if topo:
            kw.update(top=1, top_color="#8EA9C8")
        if total:
            kw.update(bold=True, bg_color="#FFE7D1", top=2, top_color=AZUL_2, font_color="#002E5D")
        if k == "encargos_pct":
            kw["num_format"] = PCT
            kw["align"] = "center"
        elif k in ("texto", "nome", "cargo", "setor_aba"):
            if k == "nome":
                kw["bold"] = True
        else:
            kw["num_format"] = REAIS
            if k == "total" and not total:
                kw.update(bold=True, bg_color="#FFF4EA" if not zebra else "#FDEBDB")
            if k == "fora" and not total:
                kw["font_color"] = "#7F7F7F"
        return self.f(**kw)


FIXAS = [("setor_aba", "SETOR", 22), ("nome", "FUNCIONÁRIO", 38), ("cargo", "FUNÇÃO", 28),
         ("salario_contratual", "SALÁRIO CONTRATUAL", 14)]
LARGURA = {"total": 15, "fora": 15, "encargos_pct": 10}


def _faixas(ws, est, titulo: str, sub: str, ncol: int) -> None:
    """O título da aba numa faixa azul, o subtítulo e o fio laranja da marca."""
    ws.hide_gridlines(2)
    ws.set_row(0, 30)
    ws.merge_range(0, 0, 0, ncol - 1, titulo, est.titulo)
    ws.set_row(1, 18)
    ws.merge_range(1, 0, 1, ncol - 1, sub, est.sub)
    ws.set_row(2, 3)
    for j in range(ncol):
        ws.write_blank(2, j, None, est.faixa)


def _impressao(ws, titulo: str, ult_linha_cab: int) -> None:
    ws.set_landscape()
    ws.set_paper(9)  # A4
    ws.fit_to_pages(1, 0)
    ws.set_margins(left=0.3, right=0.3, top=0.5, bottom=0.5)
    ws.repeat_rows(ult_linha_cab - 1, ult_linha_cab)
    ws.set_footer(f"&L&8{titulo}&R&8Página &P de &N")


def _cabecalhos(ws, est, colunas, linha: int) -> None:
    """A linha dos blocos (identificação, verbas, provisões e encargos, custo) e a dos nomes das colunas."""
    ws.set_row(linha, 16)
    ws.set_row(linha + 1, 34)
    j = 0
    while j < len(colunas):
        b = colunas[j][2]
        fim = j
        while fim + 1 < len(colunas) and colunas[fim + 1][2] == b:
            fim += 1
        if fim > j:
            ws.merge_range(linha, j, linha, fim, BLOCOS[b][0], est.bloco(b))
        else:
            ws.write(linha, j, BLOCOS[b][0], est.bloco(b))
        j = fim + 1
    for j, (k, t, b, largura) in enumerate(colunas):
        ws.write(linha + 1, j, t.upper(), est.cab(b))
        ws.set_column(j, j, largura)


def _aba(ws, est, titulo: str, sub: str, linhas: list[dict], valores) -> None:
    colunas = [(k, t, "id", w) for k, t, w in FIXAS] + [(k, t, b, LARGURA.get(k, 13)) for k, t, b in valores]
    _faixas(ws, est, titulo, sub, len(colunas))
    cab = 3
    _cabecalhos(ws, est, colunas, cab)
    primeira = cab + 2
    i = primeira
    linhas = sorted(linhas, key=lambda x: ((x["setor_aba"] == SEM_SETOR), x["setor_aba"].casefold(), x["nome"]))
    anterior = None
    for n, x in enumerate(linhas):
        topo = anterior is not None and x["setor_aba"] != anterior
        anterior = x["setor_aba"]
        zebra = n % 2 == 1
        ws.set_row(i, 17)
        for j, (k, _, _, _) in enumerate(colunas):
            fmt = est.celula(k, zebra, topo)
            if k in ("setor_aba", "nome", "cargo"):
                ws.write_string(i, j, (x.get(k) or "").strip(), fmt)
            else:
                ws.write_number(i, j, x.get(k) or 0, fmt)
        i += 1
    t = somar(linhas)
    ws.set_row(i, 20)
    ws.write_string(i, 0, "TOTAL", est.celula("texto", total=True))
    ws.write_string(i, 1, f"{len(linhas)} pessoa(s)", est.celula("texto", total=True))
    ws.write_string(i, 2, "", est.celula("texto", total=True))
    cel = _celula
    for j, (k, _, _, _) in enumerate(colunas[3:], start=3):
        fmt = est.celula(k, total=True)
        if k == "encargos_pct":
            tot, ver = colunas.index(next(c for c in colunas if c[0] == "total")), \
                colunas.index(next(c for c in colunas if c[0] == "total_verbas"))
            ws.write_formula(i, j, f"=IF({cel(i, tot)}=0,0,({cel(i, tot)}-{cel(i, ver)})/{cel(i, tot)})", fmt,
                             t.get(k) or 0)
        else:
            ws.write_formula(i, j, f"=SUBTOTAL(9,{cel(primeira, j)}:{cel(i - 1, j)})", fmt, t.get(k) or 0)
    if linhas:
        ws.autofilter(cab + 1, 0, i - 1, len(colunas) - 1)
    ws.freeze_panes(cab + 2, 2)
    _impressao(ws, titulo, cab + 1)


def _resumo(ws, est, d, lista, visao, a_parte) -> None:
    colunas = [("nome", "ABA" if visao == "grupo" else "ABA (ÁREA)", 34), ("pessoas", "PESSOAS", 10),
               ("total_verbas", "VERBAS DA FOLHA", 16), ("provisoes", "FÉRIAS, 1/3 E 13º", 16),
               ("encargos", "INSS, FGTS E MULTA", 16), ("total", "CUSTO TOTAL", 17), ("encargos_pct", "% ENCARGOS", 11),
               ("medio", "CUSTO MÉDIO", 14)]
    ncol = len(colunas)
    _faixas(ws, est, f"CUSTO PESSOAL · {_mes(d['competencia']).upper()}",
            "Resumo do mês · " + ("por área, com o total de cada empresa" if visao == "setor"
                                  else "pelas abas da planilha antiga"), ncol)
    if LOGO.exists():  # o logo da Mais Vida no canto direito da faixa do título
        ws.set_row(0, 40)
        ws.insert_image(0, ncol - 2, str(LOGO), {"x_scale": 0.21, "y_scale": 0.21, "x_offset": 92, "y_offset": 8,
                                                 "object_position": 3})
    t = d["total"]
    # os números do mês, em quatro quadros
    kpis = [("CUSTO TOTAL", t["total"], MOEDA), ("VERBAS DA FOLHA", t["total_verbas"], MOEDA),
            ("PROVISÕES E ENCARGOS", t["total"] - t["total_verbas"], MOEDA), ("PESSOAS", t["pessoas"], "0")]
    ws.set_row(4, 16)
    ws.set_row(5, 28)
    rot = est.f(bold=True, font_size=8, font_color="#44546A", bg_color="#EEF2F7", align="center", border_color="#EEF2F7")
    for n, (r, v, nf) in enumerate(kpis):
        c0 = n * 2
        ws.merge_range(4, c0, 4, c0 + 1, r, rot)
        ws.merge_range(5, c0, 5, c0 + 1, v, est.f(bold=True, font_size=15, num_format=nf, align="center",
                                                  font_color=LARANJA if n == 0 else AZUL, bg_color="#FFFFFF",
                                                  border_color="#EEF2F7"))
    cab = 7
    ws.set_row(cab, 30)
    for j, (k, tt, w) in enumerate(colunas):
        ws.write(cab, j, tt, est.f(bold=True, bg_color=AZUL, font_color="#FFFFFF", align="center", text_wrap=True,
                                   border_color=AZUL))
        ws.set_column(j, j, w)
    i = cab + 1

    def linha(nome, x, n, total=False, planilha=None):
        nonlocal i
        zebra = n % 2 == 1 and not total
        prov = sum(x.get(k) or 0 for k in ("ferias", "terco", "decimo"))
        enc = sum(x.get(k) or 0 for k in ("inss", "fgts", "multa"))
        vals = {"pessoas": x["pessoas"], "total_verbas": x["total_verbas"], "provisoes": prov, "encargos": enc,
                "total": x["total"], "encargos_pct": x["encargos_pct"],
                "medio": x["total"] / x["pessoas"] if x["pessoas"] else 0}
        ws.set_row(i, 18 if not total else 20)
        if planilha:
            ws.write_url(i, 0, f"internal:'{planilha}'!A1", est.f(font_color="#1F4E99", underline=1,
                                                                   **({"bg_color": "#F6F8FB"} if zebra else {})),
                         string=nome)
        else:
            ws.write_string(i, 0, nome, est.celula("texto", zebra, total=total))
        for j, (k, _, _) in enumerate(colunas[1:], start=1):
            v = vals[k]
            if k == "pessoas":
                ws.write_number(i, j, v, est.f(num_format="0", align="center", **(
                    {"bold": True, "bg_color": "#FFE7D1", "top": 2, "top_color": AZUL_2} if total else
                    ({"bg_color": "#F6F8FB"} if zebra else {}))))
            else:
                ws.write_number(i, j, v, est.celula(k if k in ("encargos_pct", "total") else "valor", zebra,
                                                    total=total))
        i += 1

    if visao == "setor":
        por_empresa: dict[str, list[dict]] = {}
        for a in lista:
            por_empresa.setdefault(a["empresa"], []).append(a)
        for empresa, abas_ in por_empresa.items():
            n = 0
            for a in abas_:
                if len(abas_) > 1 or a["nome"] != empresa:
                    linha(a["nome"], somar(a["linhas"]), n, planilha=a["planilha"])
                    n += 1
            if len(abas_) == 1 and abas_[0]["nome"] == empresa:
                linha(f"{empresa}", somar(abas_[0]["linhas"]), 0, planilha=abas_[0]["planilha"])
            else:
                linha(f"Total {empresa}", somar([x for a in abas_ for x in a["linhas"]]), 0, total=True)
            i += 1
    else:
        for n, a in enumerate(lista):
            linha(a["nome"], somar(a["linhas"]), n, planilha=a["planilha"])
        i += 1
    ws.set_row(i, 22)
    ws.write_string(i, 0, "TOTAL GERAL", est.f(bold=True, font_color="#FFFFFF", bg_color=LARANJA,
                                                     border_color=LARANJA, font_size=11))
    x = d["total"]
    prov = sum(x.get(k) or 0 for k in ("ferias", "terco", "decimo"))
    enc = sum(x.get(k) or 0 for k in ("inss", "fgts", "multa"))
    final = {"pessoas": x["pessoas"], "total_verbas": x["total_verbas"], "provisoes": prov, "encargos": enc,
             "total": x["total"], "encargos_pct": x["encargos_pct"], "medio": x["total"] / x["pessoas"] if x["pessoas"] else 0}
    for j, (k, _, _) in enumerate(colunas[1:], start=1):
        nf = "0" if k == "pessoas" else PCT if k == "encargos_pct" else REAIS
        ws.write_number(i, j, final[k], est.f(bold=True, font_color="#FFFFFF", bg_color=LARANJA, border_color=LARANJA,
                                              font_size=11, num_format=nf, **({"align": "center"} if k != "total_verbas"
                                                                              and nf != REAIS else {})))
    i += 2
    notas = ["O total geral não tem os funcionários à parte nem o pró-labore"
             + (f" (aba \"{a_parte}\")." if a_parte else "."),
             "Provisões como na planilha: férias e 13º = base ÷ 12, 1/3 = férias ÷ 3 (base = verbas sem salário-família "
             "e ajuda de custo). INSS e FGTS pelas taxas reais de cada extrato.",
             "Férias e rescisão pagas no mês ficam fora do custo (já entram pela provisão)."]
    for ex in d.get("extratos") or []:
        notas.append(f"Extrato: {ex['unidade']} · {ex['pessoas']} pessoa(s) · enviado em "
                     f"{(ex['enviado_em'] or '')[:16].replace('T', ' ')} por {ex['enviado_por']}")
    for f in d.get("faltando") or []:
        notas.append(f"Atenção: falta o extrato de {f}; os totais estão sem essa empresa.")
    for n in notas:
        ws.merge_range(i, 0, i, ncol - 1, n, est.nota)
        i += 1
    ws.freeze_panes(cab + 1, 0)
    _impressao(ws, "Resumo", cab + 1)


def _a_parte(ws, est, d, valores) -> None:
    colunas = [(k, t, "id", w) for k, t, w in FIXAS] + [(k, t, b, LARGURA.get(k, 13)) for k, t, b in valores]
    _faixas(ws, est, "À PARTE", f"Fora do total geral · custo pessoal de {_mes(d['competencia'])}", len(colunas))
    i = 3
    if d.get("a_parte"):
        _cabecalhos(ws, est, colunas, i)
        i += 2
        for n, x in enumerate(sorted(d["a_parte"], key=lambda x: (x.get("setor") or "", x["nome"]))):
            ws.set_row(i, 17)
            for j, (k, _, _, _) in enumerate(colunas):
                fmt = est.celula(k, n % 2 == 1)
                if k == "setor_aba":
                    ws.write_string(i, j, x.get("setor") or "", fmt)
                elif k in ("nome", "cargo"):
                    ws.write_string(i, j, (x.get(k) or "").strip(), fmt)
                else:
                    ws.write_number(i, j, x.get(k) or 0, fmt)
            i += 1
        t = somar(d["a_parte"])
        ws.write_string(i, 0, "TOTAL", est.celula("texto", total=True))
        ws.write_string(i, 1, f"{len(d['a_parte'])} pessoa(s)", est.celula("texto", total=True))
        ws.write_string(i, 2, "", est.celula("texto", total=True))
        for j, (k, _, _, _) in enumerate(colunas[3:], start=3):
            ws.write_number(i, j, t.get(k) or 0, est.celula(k, total=True))
        i += 3
    if d.get("pro_labore"):
        ws.set_row(i, 30)
        for j, tt in enumerate(("PRÓ-LABORE", "EMPRESA", "VALOR", "INSS DA EMPRESA (20%)")):
            ws.write(i, j, tt, est.f(bold=True, bg_color=AZUL, font_color="#FFFFFF", align="center", text_wrap=True,
                                     border_color=AZUL))
        i += 1
        for n, p in enumerate(d["pro_labore"]):
            ws.write_string(i, 0, p["nome"], est.celula("nome", n % 2 == 1))
            ws.write_string(i, 1, p["unidade"], est.celula("texto", n % 2 == 1))
            ws.write_number(i, 2, p["valor"], est.celula("valor", n % 2 == 1))
            ws.write_number(i, 3, p["inss"], est.celula("valor", n % 2 == 1))
            i += 1
    ws.freeze_panes(3, 0)
    _impressao(ws, "À parte", 4)
