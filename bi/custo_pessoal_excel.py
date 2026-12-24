"""O custo pessoal de uma competência em Excel (XlsxWriter), no formato da planilha que o RH preenchia: uma planilha de
resumo e uma por setor (visão "setor": a empresa no nome da planilha; visão "grupo": as abas da planilha antiga), com
as mesmas colunas da página e o total de cada uma. Os valores vão como números; o total é a soma de todas as linhas (na
planilha antiga, algumas somas pulavam pessoas). Os setores à parte e o pró-labore ficam numa planilha "À parte", fora
do total geral. Os dados vêm prontos de bi/custo_pessoal.py (CustoPessoal.tabela).
"""
from __future__ import annotations

import io
import re

from .arquivos import EXCEL, _importar
from .custo_pessoal import COLUNAS, CONTA, agrupar, somar

REAIS = '#,##0.00;-#,##0.00;"-"'
PCT = "0.0%"
FIXAS = [("nome", "Funcionário", 36), ("cargo", "Função", 28), ("salario_contratual", "Salário Contratual", 13)]
VALORES = [(k, t, 12) for k, t, _ in COLUNAS] + [(k, t, 12 if k != "fora" else 14) for k, t in CONTA]


def _mes(competencia: str) -> str:
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
             "novembro", "dezembro"]
    ano, mes = competencia.split("-")
    return f"{meses[int(mes) - 1]} de {ano}"


def nome_arquivo(competencia: str, visao: str) -> str:
    ano, mes = competencia.split("-")
    return f"Custo pessoal - {mes}-{ano}{' (como a planilha)' if visao == 'grupo' else ''}.xlsx"


class _Planilhas:
    """Os nomes das planilhas: no máximo 31 letras, sem os caracteres que o Excel recusa, e sem repetir."""

    def __init__(self):
        self.usados = set()

    def __call__(self, nome: str) -> str:
        base = re.sub(r"[\[\]:*?/\\]", "-", nome).strip()[:31] or "Planilha"
        n, saida = 2, base
        while saida.lower() in self.usados:
            sufixo = f" ({n})"
            saida, n = base[:31 - len(sufixo)] + sufixo, n + 1
        self.usados.add(saida.lower())
        return saida


def documento(d: dict, visao: str) -> bytes:
    """O Excel da competência (d = CustoPessoal.tabela; visao = "setor" ou "grupo")."""
    if not d.get("linhas"):
        raise ValueError("não há extratos nesta competência para exportar")
    xlsxwriter = _importar(EXCEL)
    saida = io.BytesIO()
    wb = xlsxwriter.Workbook(saida, {"in_memory": True})
    wb.set_properties({"title": f"Custo pessoal de {_mes(d['competencia'])}", "author": "Painel Mais Vida"})
    e = {
        "titulo": wb.add_format({"bold": True, "font_size": 14}),
        "sub": wb.add_format({"italic": True, "font_color": "#555555"}),
        "cab": wb.add_format({"bold": True, "bg_color": "#F2F2F2", "border": 1, "text_wrap": True, "valign": "vcenter",
                              "align": "center"}),
        "texto": wb.add_format({"border": 1}),
        "reais": wb.add_format({"num_format": REAIS, "border": 1}),
        "pct": wb.add_format({"num_format": PCT, "border": 1}),
        "tot_texto": wb.add_format({"bold": True, "border": 1, "bg_color": "#FFF2CC"}),
        "tot_reais": wb.add_format({"bold": True, "num_format": REAIS, "border": 1, "bg_color": "#FFF2CC"}),
        "tot_pct": wb.add_format({"bold": True, "num_format": PCT, "border": 1, "bg_color": "#FFF2CC"}),
        "fora": wb.add_format({"num_format": REAIS, "border": 1, "font_color": "#7F7F7F"}),
    }
    nome = _Planilhas()
    grupos = agrupar(d["linhas"], visao)
    _resumo(wb.add_worksheet(nome("Resumo")), e, d, grupos, visao)
    for g in grupos:
        if visao == "grupo":
            _setor(wb.add_worksheet(nome(g["nome"])), e, d, g["nome"], g["linhas"])
            continue
        for s in g["setores"]:
            rotulo = s["nome"] if len(grupos) == 1 else f"{s['nome']} - {g['nome'].split(' ')[0]}"
            _setor(wb.add_worksheet(nome(rotulo)), e, d, f"{s['nome']} · {g['nome']}", s["linhas"])
    if d.get("a_parte") or d.get("pro_labore"):
        _a_parte(wb.add_worksheet(nome("À parte")), e, d)
    wb.close()
    return saida.getvalue()


def _cabecalho(ws, e, titulo: str, sub: str, colunas, linha: int = 3) -> int:
    ws.write(0, 0, titulo, e["titulo"])
    ws.write(1, 0, sub, e["sub"])
    for j, (_, t, largura) in enumerate(colunas):
        ws.write(linha, j, t, e["cab"])
        ws.set_column(j, j, largura)
    ws.set_row(linha, 32)
    ws.freeze_panes(linha + 1, 1)
    return linha + 1


def _valor(ws, e, i, j, k, v, total=False):
    if k == "encargos_pct":
        ws.write_number(i, j, v or 0, e["tot_pct" if total else "pct"])
    elif k == "fora" and not total:
        ws.write_number(i, j, v or 0, e["fora"])
    else:
        ws.write_number(i, j, v or 0, e["tot_reais" if total else "reais"])


def _setor(ws, e, d, titulo: str, linhas: list[dict]) -> None:
    colunas = FIXAS + VALORES
    i = _cabecalho(ws, e, titulo, f"Custo pessoal de {_mes(d['competencia'])} · {len(linhas)} pessoa(s)", colunas)
    for x in linhas:
        for j, (k, _, _) in enumerate(colunas):
            if k in ("nome", "cargo"):
                ws.write_string(i, j, x[k] or "", e["texto"])
            else:
                _valor(ws, e, i, j, k, x.get(k))
        i += 1
    t = somar(linhas)
    ws.write_string(i, 0, "TOTAL", e["tot_texto"])
    ws.write_string(i, 1, "", e["tot_texto"])
    for j, (k, _, _) in enumerate(colunas[2:], start=2):
        _valor(ws, e, i, j, k, t.get(k), total=True)


def _resumo(ws, e, d, grupos, visao) -> None:
    colunas = [("nome", "Setor" if visao == "setor" else "Grupo (aba da planilha)", 40), ("pessoas", "Pessoas", 9),
               *VALORES]
    sub = (f"Custo pessoal de {_mes(d['competencia'])} · por setor, com o total de cada empresa" if visao == "setor"
           else f"Custo pessoal de {_mes(d['competencia'])} · pelas abas da planilha antiga")
    i = _cabecalho(ws, e, "Resumo", sub, colunas)

    def linha(nome, t, total=False):
        ws.write_string(i, 0, nome, e["tot_texto" if total else "texto"])
        ws.write_number(i, 1, t["pessoas"], e["tot_reais" if total else "texto"])
        for j, (k, _, _) in enumerate(colunas[2:], start=2):
            _valor(ws, e, i, j, k, t.get(k), total)

    for g in grupos:
        if visao == "setor":
            for s in g["setores"]:
                linha(f"{s['nome']} · {g['nome']}", s["total"])
                i += 1
            linha(f"Total {g['nome']}", g["total"], total=True)
        else:
            linha(g["nome"], g["total"])
        i += 1
    linha("TOTAL GERAL (sem os itens à parte)", d["total"], total=True)
    i += 2
    ws.write(i, 0, "Os setores à parte e o pró-labore estão na planilha \"À parte\", fora do total geral.", e["sub"])
    for ex in d.get("extratos") or []:
        i += 1
        ws.write(i, 0, f"Extrato: {ex['unidade']} · {ex['pessoas']} pessoa(s) · enviado em "
                       f"{(ex['enviado_em'] or '')[:16].replace('T', ' ')} por {ex['enviado_por']}", e["sub"])


def _a_parte(ws, e, d) -> None:
    ws.write(0, 0, "À parte (fora do total geral)", e["titulo"])
    i = 2
    if d.get("a_parte"):
        colunas = [("setor", "Setor", 28), *FIXAS, *VALORES]
        i = _cabecalho(ws, e, "À parte (fora do total geral)", f"Custo pessoal de {_mes(d['competencia'])}", colunas)
        for x in d["a_parte"]:
            for j, (k, _, _) in enumerate(colunas):
                if k in ("setor", "nome", "cargo"):
                    ws.write_string(i, j, x[k] or "", e["texto"])
                else:
                    _valor(ws, e, i, j, k, x.get(k))
            i += 1
        i += 2
    if d.get("pro_labore"):
        for j, t in enumerate(("Pró-labore", "Empresa", "Valor", "INSS da empresa (20%)")):
            ws.write(i, j, t, e["cab"])
        if not d.get("a_parte"):
            ws.set_column(0, 3, 30)
        i += 1
        for p in d["pro_labore"]:
            ws.write_string(i, 0, p["nome"], e["texto"])
            ws.write_string(i, 1, p["unidade"], e["texto"])
            ws.write_number(i, 2, p["valor"], e["reais"])
            ws.write_number(i, 3, p["inss"], e["reais"])
            i += 1
