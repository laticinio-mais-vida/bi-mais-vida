"""A aba Comissão da página Premiações em Excel (XlsxWriter), para trabalhar os números. Uma planilha por parte:
- Comissão: a tabela de cada vendedor (a mesma da tela e do PDF), com o total e as observações da página embaixo;
- Por produto: a comissão de cada vendedor produto a produto (a "Comissão por produto" da tela, de todos de uma vez);
- Como promotor: o resumo de cada promotor ligado a um vendedor (só quando algum vendedor tem);
- Terceirizados e PJ: o resumo por produto deles, um total só e sem desconto (só para quem vê todos os vendedores).
Os valores vão como números (R$, % e quantidades com formato), com filtro no cabeçalho, e sem códigos internos do ERP: só
nomes. Os descontos saem positivos, na coluna "Desconto"; o A pagar e o Líquido já os tiram. Os dados vêm prontos de
bi/premiacoes.py (Premiacoes.calcular), já com o acesso de quem baixa e com os filtros de vendedor e de rota da página
(o filtro vai no título de cada planilha e no nome do arquivo; com um terceirizado ou PJ escolhido, só a planilha deles).
Só os quadros da Comissão que a pessoa vê (Premiações › Configurar › Acesso por usuário): a planilha Comissão é a
Comissão dos vendedores; Por produto e Como promotor, a Comissão por produto; Terceirizados e PJ, o quadro deles.
"""
from __future__ import annotations

import io
import math

from .arquivos import EXCEL, _importar
from . import premiacoes_pdf
from .premiacoes_pdf import (QUADROS, _em_lista, _plural, _situacao, com_filtro, filtro, mes_titulo, moeda,
                             rotulo_brindes, titulo)

FORMATOS = {"reais": '"R$" #,##0.00;-"R$" #,##0.00', "pct": "0.00%", "casas": "#,##0.00", "inteiro": "#,##0"}
# Colunas: (título, largura, formato). Formato "texto", "centro", um de FORMATOS ou "qtd" (kg ou un pela unidade da linha).
COL_COMISSAO = [("Vendedor", 34, "texto"), ("Estado", 8, "centro"), ("Vendido", 15, "reais"),
                ("Comissão das vendas", 14, "reais"), ("% médio", 9, "pct"), ("Como promotor", 14, "reais"),
                ("Devolvido", 14, "reais"), ("Desconto das devoluções", 14, "reais"), ("Brindes", 13, "reais"),
                ("Desconto dos brindes", 13, "reais"), ("A pagar", 15, "reais")]
COL_PRODUTOS = [("Vendedor", 30, "texto"), ("Estado", 8, "centro"), ("Produto", 44, "texto"), ("Vendido", 14, "reais"),
                ("% médio", 9, "pct"), ("Comissão", 13, "reais"), ("Devolvido", 13, "reais"), ("Brindes", 12, "reais"),
                ("% da tabela (hoje)", 15, "pct"), ("Desconto das devoluções", 14, "reais"),
                ("Desconto dos brindes", 13, "reais"), ("Líquido", 13, "reais")]
COL_PROMOTORES = [("Vendedor que recebe", 30, "texto"), ("Estado", 8, "centro"), ("Promotor no ERP", 40, "texto"),
                  ("Vendido", 14, "reais"), ("% médio", 9, "pct"), ("Comissão", 13, "reais"), ("Devolvido", 13, "reais"),
                  ("Brindes", 12, "reais"), ("Desconto das devoluções", 14, "reais"),
                  ("Desconto dos brindes", 13, "reais"), ("Líquido", 13, "reais"), ("Sem % na tabela", 13, "reais")]
COL_TERCEIRIZADOS = [("Produto", 44, "texto"), ("Unidade", 9, "centro"), ("Quantidade", 13, "qtd"),
                     ("Vendido", 15, "reais"), ("Preço médio", 13, "reais"), ("Devolvida", 12, "qtd"),
                     ("Comissão", 14, "reais"), ("Comissão por unidade", 14, "reais")]


def nome_arquivo(d: dict) -> str:
    return premiacoes_pdf.nome_arquivo(d, "xlsx")


def _kg(unidade: str) -> bool:
    return (unidade or "").upper().startswith("KG")


def documento(d: dict) -> bytes:
    """O Excel da aba Comissão (d = a resposta de Premiacoes.comissao)."""
    if d["aba"] != "comissao":
        raise ValueError("só a aba Comissão sai em Excel")
    xlsxwriter = _importar(EXCEL)
    saida = io.BytesIO()
    wb = xlsxwriter.Workbook(saida, {"in_memory": True})
    wb.set_properties({"title": com_filtro(f"{titulo(d)} · {mes_titulo(d)}", d), "author": "Painel Mais Vida"})
    e = _Estilos(wb)
    quadros = d.get("quadros", QUADROS)
    # Com um terceirizado ou PJ escolhido, só a planilha deles.
    if "vendedores" in quadros and not (d.get("filtros") or {}).get("terceirizado"):
        _comissao(wb, e, d)
    if d["vendedores"] and "produtos" in quadros:
        _produtos(wb, e, d)
        if any(v.get("promotores") for v in d["vendedores"]):
            _promotores(wb, e, d)
    if d.get("terceirizados"):
        _terceirizados(wb, e, d, d["terceirizados"])
    wb.close()
    return saida.getvalue()


class _Estilos:
    """Os formatos da planilha, criados uma vez (o XlsxWriter guarda cada combinação)."""

    def __init__(self, wb):
        self.wb = wb
        self.titulo = wb.add_format({"bold": True, "font_size": 14, "font_color": "#002E5D"})
        self.info = wb.add_format({"font_color": "#5A6B80"})
        self.nota_tit = wb.add_format({"bold": True, "font_color": "#232D3C"})
        self.cab = wb.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#002E5D", "text_wrap": True,
                                  "valign": "vcenter", "border": 1, "border_color": "#002E5D"})
        self._cache: dict[tuple[str, bool], object] = {}

    def celula(self, formato: str, total: bool = False):
        chave = (formato, total)
        if chave not in self._cache:
            f = {"bold": True, "bg_color": "#E2E8F0", "top": 1, "top_color": "#AEB9C7"} if total else {}
            if formato in FORMATOS:
                f["num_format"] = FORMATOS[formato]
            elif formato == "centro":
                f["align"] = "center"
            self._cache[chave] = self.wb.add_format(f)
        return self._cache[chave]


def _numero(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    x = float(v)
    return x if math.isfinite(x) else None


def _escrever(ws, e: _Estilos, i: int, j: int, valor, formato: str, total: bool = False) -> None:
    """Uma célula: número como número (vazio quando não há valor), texto sempre como texto (nada vira fórmula), mesmo
    numa coluna de números ("sem % na tabela")."""
    estilo = e.celula(formato, total)
    if formato in FORMATOS and not isinstance(valor, str):
        x = _numero(valor)
        if x is None:
            ws.write_blank(i, j, None, estilo)
        else:
            ws.write_number(i, j, x, estilo)
    elif valor is None or valor == "":
        ws.write_blank(i, j, None, estilo)
    else:
        ws.write_string(i, j, str(valor), estilo)


def _planilha(wb, e: _Estilos, nome: str, titulo: str, linhas_info: list[str], colunas, linhas: list[list],
              total: list | None = None, notas: list[str] = (), vazio: str = "") -> None:
    """Uma planilha: o título e as linhas de informação em cima, o cabeçalho com filtro e congelado, uma linha por item,
    o total (fora do filtro, para não entrar na ordenação) e as observações embaixo. Nas colunas "qtd", o item traz
    (valor, unidade) e o formato sai da unidade (kg com duas casas; unidade sem casa quando é inteira)."""
    ws = wb.add_worksheet(nome)
    ws.write_string(0, 0, titulo, e.titulo)
    n = 1
    for t in linhas_info:
        ws.write_string(n, 0, t, e.info)
        n += 1
    cab = n + 1
    for j, (t, largura, _) in enumerate(colunas):
        ws.write_string(cab, j, t, e.cab)
        ws.set_column(j, j, largura)
    ws.set_row(cab, 30)
    i = cab
    for ln in linhas:
        i += 1
        for j, (valor, (_, _, f)) in enumerate(zip(ln, colunas)):
            if f == "qtd":
                valor, unidade = valor if isinstance(valor, tuple) else (valor, "")
                f = "casas" if _kg(unidade) or (valor is not None and abs(valor - round(valor)) > 1e-6) else "inteiro"
            _escrever(ws, e, i, j, valor, f)
    if linhas:
        ws.autofilter(cab, 0, i, len(colunas) - 1)
    elif vazio:
        i += 1
        ws.write_string(i, 0, vazio)
    ws.freeze_panes(cab + 1, 0)
    if total and linhas:
        i += 1
        for j, (valor, (_, _, f)) in enumerate(zip(total, colunas)):
            _escrever(ws, e, i, j, valor, "texto" if f == "qtd" else f, total=True)
    if notas:
        i += 2
        ws.write_string(i, 0, "Observações", e.nota_tit)
        for t in notas:
            i += 1
            ws.write_string(i, 0, f"• {t}", e.info)


def _comissao(wb, e: _Estilos, d: dict) -> None:
    brindes = rotulo_brindes(d["motivos_brindes"])
    terc = d.get("terceirizados")
    sem_brindes, sem_promotor = d.get("sem_brindes"), d.get("sem_comissao_promotores")
    estados = [f"{x['estado']}: {_plural(x['vendedores'], 'vendedor', 'vendedores')}, {moeda(x['a_pagar'])}"
               for x in d.get("por_estado") or []]
    if terc:
        estados.append(f"Terceirizados e PJ (planilha à parte): {moeda(terc['total']['comissao'])}")
    info = [_situacao(d),
            f"A comissão das vendas a clientes e a de promotor (o % gravado no ERP), menos as devoluções e os brindes "
            f"{brindes} (× o % de hoje da tabela do ERP). Só as equipes BA e ES"
            + ("; os terceirizados e PJ vão num total à parte." if terc else "."),
            *(["Só os clientes da rota (a área do cadastro de hoje); a comissão como promotor fica fora."]
              if (d.get("filtros") or {}).get("rota") is not None else []),
            *([" · ".join(estados)] if estados else [])]
    linhas = [[v["nome"], v["estado"], v["vendido"], v["comissao_vendas"], v["pct"],
               None if sem_promotor else v.get("comissao_promotor"), v["devolvido"], v["desc_devolucoes"],
               None if sem_brindes else v["brindes"], v["desc_brindes"], v["a_pagar"]] for v in d["vendedores"]]
    t = d["total"]
    total = [f"Total ({_plural(t['vendedores'], 'vendedor', 'vendedores')})", "", t["vendido"], t["comissao_vendas"],
             t["pct"], None if sem_promotor else t.get("comissao_promotor"), t["devolvido"], t["desc_devolucoes"],
             None if sem_brindes else t["brindes"], t["desc_brindes"], t["a_pagar"]]
    _planilha(wb, e, "Comissão", com_filtro(f"Comissão dos vendedores · {mes_titulo(d)}", d), info, COL_COMISSAO,
              linhas, total, d.get("avisos") or [],
              vazio=f"Nada de comissão com o filtro escolhido ({filtro(d)}) em {d['mes']['rotulo']}." if filtro(d)
              else f"Nenhum vendedor das equipes BA e ES do seu acesso vendeu em {d['mes']['rotulo']}.")


def _produtos(wb, e: _Estilos, d: dict) -> None:
    linhas = []
    for v in d["vendedores"]:
        for p in v["produtos"]:
            tabela = "sem % na tabela" if p["sem_pct"] else p["pct_tabela"]
            linhas.append([v["nome"], v["estado"], p["nome"], p["vendido"], p["pct"] if p["vendido"] else None,
                           p["comissao"], p["devolvido"], p["brindes"], tabela, p["desc_devolucoes"],
                           p["desc_brindes"], p["liquido"]])
    # O total arredonda cada vendedor ao centavo e soma, como a planilha Comissão e a tela: somar os produtos direto
    # pode dar um centavo de diferença. (Importado aqui: bi/premiacoes.py importa este módulo.)
    from .premiacoes import centavos
    soma = lambda k: round(sum(centavos(sum(p[k] for p in v["produtos"])) for v in d["vendedores"]), 2)  # noqa: E731
    vendido, comissao = soma("vendido"), soma("comissao")
    total = ["Total", "", "", vendido, comissao / vendido if vendido else None, comissao, soma("devolvido"),
             soma("brindes"), None, soma("desc_devolucoes"), soma("desc_brindes"), soma("liquido")]
    promotor = any(v.get("promotores") for v in d["vendedores"])
    _planilha(wb, e, "Por produto", com_filtro(f"Comissão por produto · {mes_titulo(d)}", d),
              [_situacao(d),
               "As vendas, devoluções e brindes de cada vendedor, produto a produto. % médio = a comissão que o ERP "
               "gravou ÷ o vendido; % da tabela = o de hoje, usado nos descontos (sem % na tabela, a devolução e o "
               "brinde não descontam).",
               *(["O Líquido aqui é só das vendas do próprio vendedor: a comissão como promotor está na planilha "
                  "Como promotor, e o A pagar da planilha Comissão soma as duas."] if promotor else [])],
              COL_PRODUTOS, linhas, total)


def _promotores(wb, e: _Estilos, d: dict) -> None:
    linhas = [[v["nome"], v["estado"], p["nome"], p["vendido"], p["pct"] if p["vendido"] else None, p["comissao"],
               p["devolvido"], p["brindes"], p["desc_devolucoes"], p["desc_brindes"], p["liquido"], p["sem_pct"] or None]
              for v in d["vendedores"] for p in v.get("promotores") or []]
    soma = lambda k: sum(p[k] for v in d["vendedores"] for p in v.get("promotores") or [])  # noqa: E731
    vendido, comissao = soma("vendido"), soma("comissao")
    total = ["Total", "", "", vendido, comissao / vendido if vendido else None, comissao, soma("devolvido"),
             soma("brindes"), soma("desc_devolucoes"), soma("desc_brindes"), soma("liquido"), soma("sem_pct") or None]
    _planilha(wb, e, "Como promotor", com_filtro(f"Comissão como promotor · {mes_titulo(d)}", d),
              [_situacao(d),
               "O valor de cada item × o % do promotor ligado ao vendedor (clientes passados à central, promotoras), "
               "nas vendas de outro vendedor; os descontos, × o % de hoje do promotor. Sem % na tabela = devoluções e "
               "brindes de produtos sem % do promotor, que não descontam."],
              COL_PROMOTORES, linhas, total)


def _terceirizados(wb, e: _Estilos, d: dict, terc: dict) -> None:
    nomes = [v["nome"] for v in terc["vendedores"]]
    linhas = [[p["nome"], "kg" if _kg(p["unidade"]) else "un", (p["quantidade"], p["unidade"]), p["vendido"],
               p["preco_medio"], (p["devolvida"] or None, p["unidade"]), p["comissao"], p["por_unidade"]]
              for p in terc["produtos"]]
    t = terc["total"]
    _planilha(wb, e, "Terceirizados e PJ", com_filtro(f"Comissão dos terceirizados e PJ · {mes_titulo(d)}", d),
              [_situacao(d),
               "Um total só, por produto: a comissão que o ERP gravou nas vendas a cliente deles, sem desconto de "
               "devoluções ou brindes; a devolvida (pela data da nota) só entra na comissão por unidade = comissão ÷ "
               "(quantidade − devolvida).",
               f"Entram: {_em_lista(nomes) or 'ninguém (escolha em Configurar)'}."],
              COL_TERCEIRIZADOS, linhas,
              [f"Total ({_plural(t['produtos'], 'produto', 'produtos')})", "", None, t["vendido"], None, None,
               t["comissao"], None],
              vazio=f"Nenhuma venda dos terceirizados e PJ com o filtro escolhido ({filtro(d)}) em "
                    f"{d['mes']['rotulo']}." if filtro(d) else f"Nenhum dos terceirizados e PJ vendeu em {d['mes']['rotulo']}.")
