"""Página Premiações (bi/premiacoes.py): vendedores (a página "Premiacao Vendedores" do Power BI), supervisores (os
regulamentos de nov/2026) e comissão.

Usa o cache sintético de tests/apoio.py (setembro/26; carteira: clientes 1 e 3 do ES, 2 e 7 do BA, 4 do Edir; hoje, para
a inadimplência, é 01/10/2026; o início dos dados é 01/01/2026), mais os brindes de BRINDES e o que cada teste acrescenta.
"""
from __future__ import annotations

import copy
import datetime as dt
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import duckdb

from bi import premiacoes_pdf
from bi.configuracao import Regras, padrao as padrao_metas
from bi.premiacoes import (ConfigPremiacoes, Premiacoes, _valida, adicional_inadimplencia, alcance, centavos, clientes_para,
                           conta_supervisor, faixa_vendedor, janela, nome_cliente, padrao, pct_bonus, pct_devolucao,
                           pct_faixa, proxima, proxima_faixa)
from bi.sugestao import ler_mes, texto_mes
from tests.apoio import BA, EDIR, ES, BaseBanco, ConfiguracaoFixa, criar_calc

D = dt.date
SET = D(2026, 9, 1)
FAIXAS = padrao()["vendedores"]["faixas"]
LIGACAO_PADRAO = padrao()["comissao"]["promotores"]  # promotor → vendedor da comissão de promotor
TERC_PADRAO = padrao()["comissao"]["terceirizados"]  # os terceirizados e PJ do padrão
REGRAS = padrao()["supervisores"]
# (data, vendedor, cliente, tipo, produto, motivo, valor, quantidade)
BRINDES = [
    (D(2026, 9, 8), ES, 1, "CLIENTE", 27, 16, 30.0, 1.0),          # brinde vencido
    (D(2026, 9, 9), ES, 3, "CLIENTE", 32, 26, 20.0, 1.0),          # degustação, mussarela
    (D(2026, 9, 9), BA, 2, "FUNCIONARIO", 27, 16, 999.0, 1.0),     # código de outro cadastro: fica fora
    (D(2026, 8, 9), ES, 1, "CLIENTE", 27, 16, 70.0, 1.0),          # outro mês
]
# Comissão. Vendas com a comissão que o ERP gravou (data, vendedor, tipo, produto, valor, comissão) e a tabela de hoje
# (vendedor, produto, %). O Rubens (ES) tinha 1% na mussarela no dia da venda e hoje tem 2%; a manteiga saiu com 0%.
COMISSAO_VENDAS = [
    (D(2026, 9, 2), ES, "CLIENTE", 32, 1000.0, 10.0),
    (D(2026, 9, 2), ES, "CLIENTE", 27, 300.0, 0.0),        # vendida antes de a manteiga ter % na tabela
    (D(2026, 9, 15), ES, "CLIENTE", 3643, 200.0, 4.0),     # sem % na tabela hoje (o gravado vale)
    (D(2026, 9, 20), ES, "FUNCIONARIO", 32, 80.0, 0.0),    # funcionário: fora
    (D(2026, 9, 3), BA, "CLIENTE", 32, 5000.0, 75.0),
    (D(2026, 9, 3), BA, "CLIENTE", 999, 400.0, 0.0),
    (D(2026, 8, 10), BA, "CLIENTE", 32, 4000.0, 60.0),     # agosto
    (D(2026, 9, 5), EDIR, "CLIENTE", 32, 700.0, 70.0),     # Edir: comissão sobre o recebimento, fica fora
    (D(2026, 9, 6), 501, "CLIENTE", 32, 100.0, 15.0),      # terceiro, sem equipe: fora
]
PERCENTUAIS = [(ES, 32, 2.0), (ES, 27, 3.0), (BA, 32, 1.5), (EDIR, 32, 10.0)]
BRINDE_SEM_PCT = (D(2026, 9, 10), BA, 2, "CLIENTE", 999, 12, 40.0, 1.0)  # danificado no cliente; sem % na tabela
# Comissão de promotor: (tipo, data, promotor, vendedor da nota, tipo do cliente, produto, motivo, cancelada, valor,
# comissão gravada). O 89 ("SAMIRA - VENDA CALL CENTER") é de quem passou clientes para a central (aqui a Thais vende
# a eles); a 70 é uma promotora; o 77 não está ligado a ninguém.
VENDAS_PROMOTORES = [
    ("venda", D(2026, 9, 4), 89, BA, "CLIENTE", 32, None, False, 600.0, 18.0),      # 3% gravado
    ("venda", D(2026, 9, 4), 89, BA, "CLIENTE", 27, None, False, 100.0, 0.0),       # saiu sem % de promotor
    ("venda", D(2026, 9, 6), 89, BA, "FUNCIONARIO", 32, None, False, 50.0, 1.5),    # funcionário: fora
    ("devolucao", D(2026, 9, 14), 89, BA, "CLIENTE", 32, 2, False, 100.0, 3.0),     # 100 × 3% de hoje
    ("devolucao", D(2026, 9, 15), 89, BA, "CLIENTE", 32, 2, True, 400.0, 12.0),     # cancelada: não desconta
    ("brinde", D(2026, 9, 16), 89, BA, "CLIENTE", 27, 16, False, 20.0, 0.0),        # vencido; manteiga sem % do promotor
    ("brinde", D(2026, 9, 16), 89, BA, "CLIENTE", 32, 26, False, 30.0, 0.0),        # degustação: não desconta
    ("venda", D(2026, 8, 20), 89, BA, "CLIENTE", 32, None, False, 300.0, 9.0),      # agosto
    ("venda", D(2026, 9, 7), 77, BA, "CLIENTE", 32, None, False, 200.0, 4.0),       # promotor sem ligação: fora
    ("venda", D(2026, 9, 8), 70, ES, "CLIENTE", 32, None, False, 1000.0, 10.0),     # promotora
]
PERCENTUAIS_PROMOTORES = [(89, 32, 3.0), (70, 32, 1.0)]
PROMOTORES = [(89, "SAMIRA - VENDA CALL CENTER", 0), (70, "MICHELE PROMOTOR", 0), (77, "A CONFIRMAR", 0)]
SAMIRA = 149  # o vendedor do 89 na ligação do padrão

# As regras salvas antes dos regulamentos de nov/2026 (versão 1, como o painel gravava), com alguns valores mudados.
V1 = {
    "versao": 1,
    "vendedores": {"faixas": [{"min": 0.91, "valor": 200.0}, {"min": 0.96, "valor": 250.0}, {"min": 1.0, "valor": 350.0}]},
    "supervisores": {
        "maximo": 5000.0,
        "nomes": {"BA": "Marcos Vinicius", "ES": "Ronaldo"},
        "produtos_fora_mix": [32, 12551],
        "motivos_improprios": [3, 4, 10, 11, 12, 13, 14, 15, 16],
        "receita": {"peso": 0.25, "minimo": 0.8},
        "mix": {"peso": 0.15, "minimo": 0.85, "meta": {"BA": 0.5, "ES": 0.6}},
        "inadimplencia": {"peso": 0.1, "meta": {"BA": 0.0042, "ES": 0.005}, "dias": 45},
        "positivacao": {"peso": 0.25, "minimo": 0.8},
        "devolucoes": {"peso": 0.25, "meta": {"BA": 0.015, "ES": 0.015}},
        "ajustes": {"2026-09": {"BA": {"fat": 2000000.0}, "ES": {"cli": 990}}},
    },
    "comissao": {"motivos_brindes": [10, 16]},
}
CHAVES_V1 = {"ajustes", "nomes", "maximo", "motivos_improprios", "receita", "mix", "inadimplencia", "positivacao",
             "devolucoes"}
ESCALAS_CLIENTES = ("escala_positivacao", "escala_novos", "escala_reativacao")


def so_escala_antiga(sup: dict, faixas) -> dict:
    """As regras dos supervisores como eram salvas até 12/11/2026: uma escala só para positivação, novos e reativação."""
    sup = {k: v for k, v in sup.items() if k not in ESCALAS_CLIENTES}
    sup["escala_clientes"] = faixas
    return sup

# Para acrescentar ao cache: clientes, cadastros e compras.
CLIENTE = "INSERT INTO clientes VALUES (?, ?, ?)"
DETALHE = "INSERT INTO clientes_detalhes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
VENDA = "INSERT INTO vendas_clientes VALUES (?, ?, ?, ?, ?)"
ITEM = "INSERT INTO vendas_clientes_itens VALUES (?, ?, ?, ?, ?, ?, ?)"


def cliente(cid: int, vendedor: int, cadastro: dt.date | None, compras=(), inativo: int = 0, valor: float = 100.0,
            vendedor_da_venda: int | None = None) -> list:
    """Um cliente na carteira de `vendedor`, cadastrado em `cadastro`, com compras de R$ `valor` em manteiga."""
    linhas = [(CLIENTE, [(cid, f"CLIENTE {cid}", vendedor)])]
    if cadastro:
        linhas.append((DETALHE, [(cid, f"CLIENTE {cid} LTDA", "SERRA", "ES", 1, "ROTA 1", 1, "MERCADO", inativo,
                                  cadastro)]))
    v = vendedor_da_venda or vendedor
    if compras:
        linhas += [(VENDA, [(d, v, cid, "CLIENTE", 1) for d in compras]),
                   (ITEM, [(d, v, cid, "CLIENTE", 27, valor, 1.0) for d in compras])]
    return linhas


class ConfigFixa:
    """As regras da página em memória (sem o banco)."""

    def __init__(self, cfg: dict | None = None):
        self.cfg = _valida(cfg or padrao())

    def atual(self) -> dict:
        return copy.deepcopy(self.cfg)


def ind(cartao: dict, k: str) -> dict | None:
    return next((x for x in cartao["indicadores"] if x["id"] == k), None)


TEM_PYPDF = importlib.util.find_spec("pypdf") is not None
TEM_FPDF = importlib.util.find_spec("fpdf") is not None
TEM_XLSX = importlib.util.find_spec("xlsxwriter") is not None


def texto_pdf(conteudo: bytes) -> str:
    """O texto de um PDF (o pypdf é o mesmo que lê o Serasa na página de crédito)."""
    from pypdf import PdfReader
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(conteudo)).pages)


def planilhas_excel(conteudo: bytes) -> dict[str, list[list]]:
    """Cada planilha de um Excel, na ordem: as linhas com as células em ordem (vazias como None; números como texto)."""
    from bi.planilhas import _abas, _linhas, _strings
    saida = {}
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        strings = _strings(z)
        for nome, caminho in _abas(z):
            saida[nome] = [[c.get(j) for j in range(max(c, default=-1) + 1)] for c in _linhas(z, caminho, strings)]
    return saida


def linha_de(planilha: list[list], primeira: str) -> list:
    """A linha que começa com o texto dado."""
    return next(ln for ln in planilha if ln and ln[0] == primeira)


class TestFuncoes(unittest.TestCase):
    def test_faixas(self):
        self.assertIsNone(faixa_vendedor(None, FAIXAS))
        self.assertIsNone(faixa_vendedor(0.9099, FAIXAS))
        self.assertEqual(faixa_vendedor(91 / 100, FAIXAS)["valor"], 200)
        self.assertEqual(faixa_vendedor(0.9599, FAIXAS)["valor"], 200)
        self.assertEqual(faixa_vendedor(24 / 25, FAIXAS)["valor"], 250)
        self.assertEqual(faixa_vendedor(1.0, FAIXAS)["valor"], 350)
        self.assertEqual(faixa_vendedor(1.3, FAIXAS)["valor"], 350)  # as faixas não se somam
        self.assertEqual(proxima_faixa(0.5, FAIXAS)["valor"], 200)
        self.assertEqual(proxima_faixa(0.96, FAIXAS)["valor"], 350)
        self.assertIsNone(proxima_faixa(1.0, FAIXAS))
        self.assertEqual(clientes_para(100, 0.91), 91)
        self.assertEqual(clientes_para(54, 0.96), 52)  # 51,84

    def test_escalas(self):
        fat = REGRAS["escala_faturamento"]
        for a, esperado in ((None, 0), (0.8999, 0), (0.9, 0.3), (1800 / 2000, 0.3), (0.9999, 0.3), (1.0, 1.0),
                            (1.5, 1.0)):
            with self.subTest(faturamento=a):
                self.assertEqual(pct_faixa(a, fat), esperado)
        for chave in ("escala_positivacao", "escala_novos", "escala_reativacao"):  # o padrão é igual nas três
            for a, esperado in ((0.7999, 0), (0.8, 0.4), (32 / 40, 0.4), (0.9999, 0.4), (1.0, 1.0), (1.1999, 1.0),
                                (1.2, 1.5), (24 / 20, 1.5), (3.0, 1.5)):
                with self.subTest(chave, clientes=a):
                    self.assertEqual(pct_faixa(a, REGRAS[chave]), esperado)

    def test_trava_bonus_e_devolucao(self):
        for a, esperado in ((None, 0), (0.8999, 0), (0.9, 0.5), (0.9499, 0.5), (0.95, 1.0), (1.3, 1.0)):
            with self.subTest(trava=a):
                self.assertEqual(pct_faixa(a, REGRAS["trava"]), esperado)
        for a, esperado in ((None, 0), (0.9, 0), (1.0, 0), (1.00001, 0.02), (1.0999, 0.02), (1.1, 0.05),
                            (1.2, 0.07), (1.4999, 0.07), (1.5, 0.10), (2.0, 0.10)):
            with self.subTest(bonus=a):
                self.assertEqual(pct_bonus(a, REGRAS["bonus"]), esperado)  # 100% exato não tem bônus
        for i, esperado in ((0.0, 1.0), (0.005, 1.0), (0.0050001, 0.95), (0.007, 0.95), (0.01, 0.95),
                            (0.0100001, 0.90), (0.2, 0.90), (None, 0.90)):
            with self.subTest(devolucao=i):
                self.assertEqual(pct_devolucao(i, REGRAS["devolucao"]), esperado)

    def test_adicional_da_inadimplencia(self):
        regra = {"valor": 450.0, "limite": 0.0045}
        self.assertEqual(adicional_inadimplencia(regra, 0.004, 1.0), 450)
        self.assertEqual(adicional_inadimplencia(regra, 0.0045, 0.5), 450)  # no limite; trava de 50% não reduz
        self.assertEqual(adicional_inadimplencia(regra, 0.0046, 1.0), 0)
        self.assertEqual(adicional_inadimplencia(regra, 0.0, 0.0), 0)  # a trava zerou: não recebe nada
        self.assertEqual(adicional_inadimplencia(regra, None, 1.0), 0)
        self.assertEqual(adicional_inadimplencia(None, 0.0, 1.0), 0)

    def test_exemplos_dos_regulamentos(self):
        # Ronaldo: 100% das quatro parcelas, faturamento a 105% e devolução imprópria de 0,7%
        c = conta_supervisor([1800, 1500, 1500, 1200], 1.05, 0.007, REGRAS)
        self.assertEqual((c["conquistado"], c["trava"]["valor"], c["bonus"]["total"], c["devolucao"]["total"],
                          c["premio"]), (6000, 6000, 6120, 5814, 5814))
        self.assertEqual((c["bonus"]["valor"], c["devolucao"]["valor"], c["adicional"]), (120, -306, None))
        # Valdirene: as cinco parcelas, e o critério de inadimplência atendido
        c = conta_supervisor([3150, 1800, 1350, 1350, 1350], 1.05, 0.007, REGRAS, {"valor": 450.0, "limite": 0.0045},
                             0.0045)
        self.assertEqual((c["conquistado"], c["bonus"]["total"], c["devolucao"]["total"], c["premio"]),
                         (9000, 9180, 8721, 9171))
        self.assertEqual((c["adicional"]["pago"], c["adicional"]["valor"]), (True, 450))

    def test_trava(self):
        # outubro/26 do Ronaldo: faturamento a 94% (trava de 50%) e vencido de 0,8% (mantém 95%)
        c = conta_supervisor([540, 600, 0, 1800], 2012630.37 / 2140000, 0.008, REGRAS)
        self.assertEqual((c["conquistado"], c["trava"]["pct"], c["trava"]["valor"], c["bonus"]["pct"], c["premio"]),
                         (2940, 0.5, 1470, 0, 1396.5))
        c = conta_supervisor([0, 1350, 1350, 1350], 0.85, 0.0, REGRAS, {"valor": 450.0, "limite": 0.0045}, 0.001)
        self.assertEqual((c["premio"], c["adicional"]["motivo"]), (0, "trava"))  # nem o adicional
        c = conta_supervisor([945], 0.94, 0.0, REGRAS, {"valor": 450.0, "limite": 0.0045}, 0.001)
        self.assertEqual((c["premio"], c["adicional"]["valor"]), (472.5 + 450, 450))  # inteiro com a trava de 50%

    def test_proxima_e_alcance(self):
        self.assertIsNone(alcance(10, 0))
        self.assertIsNone(alcance(None, 10))
        self.assertEqual(proxima(29, 40, REGRAS["escala_novos"], True), {"min": 0.8, "pct": 0.4, "falta": 3})
        self.assertEqual(proxima(894, 972, REGRAS["escala_positivacao"], True)["falta"], 78)
        self.assertEqual(proxima(2012630.37, 2140000, REGRAS["escala_faturamento"], False)["falta"], 127369.63)
        self.assertIsNone(proxima(25, 20, REGRAS["escala_reativacao"], True))  # 125%: já na última faixa
        self.assertIsNone(proxima(10, None, REGRAS["escala_novos"], True))

    def test_nome_do_cliente_sem_o_codigo(self):
        self.assertEqual(nome_cliente("HOJE HAMBURGUERIA (CLIENTE 5959)"), "HOJE HAMBURGUERIA")
        self.assertEqual(nome_cliente("MAHAI (CARIACICA) (CLIENTE 5153.6)"), "MAHAI (CARIACICA)")
        self.assertEqual(nome_cliente("CLIENTE 20"), "CLIENTE 20")
        self.assertEqual(nome_cliente("  "), "Cliente sem nome")

    def test_janela_da_inadimplencia(self):
        self.assertEqual([texto_mes(i) for i in janela(ler_mes("2026-10"))], ["2026-03", "2026-08"])
        self.assertEqual([texto_mes(i) for i in janela(ler_mes("2026-01"))], ["2025-06", "2025-11"])

    def test_grupo_conhecido(self):
        regras = Regras(padrao_metas(), {500: 7, 501: 8, 502: None})
        self.assertEqual(regras.grupo_conhecido(124), "ES")       # nas Configurações das metas
        self.assertEqual(regras.grupo_conhecido(500), "BA")       # pelo supervisor do ERP
        self.assertIsNone(regras.grupo_conhecido(501))            # terceiros
        self.assertIsNone(regras.grupo_conhecido(502))            # sem supervisor
        self.assertEqual(regras.grupo_vendedor(502), "ES")        # Metas continua mandando para o ES


class TestRegras(unittest.TestCase):
    def test_padrao(self):
        cfg = _valida(padrao())
        self.assertEqual(cfg, padrao())
        self.assertEqual(_valida(cfg), cfg)  # idempotente
        s = cfg["supervisores"]
        self.assertEqual(cfg["versao"], 2)
        self.assertEqual([(f["min"], f["valor"]) for f in cfg["vendedores"]["faixas"]], [(0.91, 200), (0.96, 250), (1.0, 350)])
        self.assertEqual([(x["id"], x["nome"], x["estado"], x["variavel"]) for x in s["lista"]],
                         [("marcos", "Marcos", "BA", 6000), ("ronaldo", "Ronaldo", "ES", 6000),
                          ("valdirene", "Valdirene", "ES", 9000)])
        for x in s["lista"]:
            self.assertAlmostEqual(sum(x["pesos"].values()), 1)
            self.assertEqual(x["metas_padrao"], {"novos": 40, "reativacao": 20})
        self.assertEqual(s["lista"][0]["pesos"], {"faturamento": 0.3, "mix": 0, "positivacao": 0.25, "novos": 0.25,
                                                  "reativacao": 0.2})
        self.assertEqual([x["inadimplencia"] for x in s["lista"]], [None, None, {"valor": 450, "limite": 0.0045}])
        self.assertEqual((s["motivos_vencido"], s["produtos_fora_mix"], s["dias_sem_compra"], s["dias_inadimplencia"]),
                         ([3, 16], [32, 12551, 12552], 60, 30))
        self.assertFalse(CHAVES_V1 & set(s))  # o código antigo ainda abre uma versão nova, se precisar voltar
        self.assertNotIn("escala_clientes", s)
        clientes = [{"min": 0.8, "pct": 0.4}, {"min": 1.0, "pct": 1.0}, {"min": 1.2, "pct": 1.5}]
        self.assertEqual([s[k] for k in ESCALAS_CLIENTES], [clientes] * 3)
        s["escala_novos"].append({"min": 2, "pct": 2})
        self.assertEqual(s["escala_positivacao"], clientes)  # listas separadas, não a mesma

    def test_escalas_de_cada_indicador(self):
        # Salvas até 12/11/2026: a escala única vira a de cada um dos três, e nada muda na conta.
        antiga = [{"min": 0.7, "pct": 0.5}, {"min": 1.0, "pct": 1.0}]
        cfg = padrao()
        cfg["supervisores"] = so_escala_antiga(cfg["supervisores"], antiga)
        s = _valida(cfg)["supervisores"]
        self.assertNotIn("escala_clientes", s)
        self.assertEqual([s[k] for k in ESCALAS_CLIENTES], [antiga] * 3)
        self.assertEqual(_valida({**cfg, "supervisores": s})["supervisores"], s)  # já convertida, fica igual
        # A escala própria vale mais que a antiga; quem não traz a sua fica com a cópia da antiga.
        cfg["supervisores"]["escala_novos"] = [{"min": "1.1", "pct": "1"}, {"min": 0.9, "pct": 0.5}]
        s = _valida(cfg)["supervisores"]
        self.assertEqual(s["escala_novos"], [{"min": 0.9, "pct": 0.5}, {"min": 1.1, "pct": 1.0}])  # em ordem
        self.assertEqual((s["escala_positivacao"], s["escala_reativacao"]), (antiga, antiga))
        # Sem a antiga nem a própria: o padrão.
        cfg = padrao()
        del cfg["supervisores"]["escala_reativacao"]
        self.assertEqual(_valida(cfg)["supervisores"]["escala_reativacao"], padrao()["supervisores"]["escala_reativacao"])

    def test_validacao(self):
        cfg = padrao()
        cfg["vendedores"]["faixas"] = [{"min": "1", "valor": "350"}, {"min": 0.9, "valor": 100}]
        s = cfg["supervisores"]
        s["lista"][0].update(estado="ES", nome="  Marcos   Vinicius ")  # o estado não muda
        s["lista"][1]["metas_padrao"] = {"novos": "35", "reativacao": None}
        del s["lista"][2]  # quem não vem fica com o padrão
        s["trava"] = [{"min": 0.95, "pct": 1}, {"min": "0.9", "pct": "0.5"}]
        s["motivos_vencido"] = [16, "3", 3]
        s["metas_mes"] = {"2026-09": {"marcos": {"fat": "2000000", "cli": "", "novos": 0}, "ronaldo": {}}}
        v = _valida(cfg)
        sv = v["supervisores"]
        self.assertEqual(v["vendedores"]["faixas"], [{"min": 0.9, "valor": 100}, {"min": 1.0, "valor": 350}])  # em ordem
        self.assertEqual([(x["id"], x["estado"]) for x in sv["lista"]], [("marcos", "BA"), ("ronaldo", "ES"),
                                                                         ("valdirene", "ES")])
        self.assertEqual(sv["lista"][0]["nome"], "Marcos Vinicius")
        self.assertEqual(sv["lista"][1]["metas_padrao"], {"novos": 35, "reativacao": None})
        self.assertEqual(sv["lista"][2], padrao()["supervisores"]["lista"][2])
        self.assertEqual(sv["trava"], [{"min": 0.9, "pct": 0.5}, {"min": 0.95, "pct": 1.0}])
        self.assertEqual(sv["motivos_vencido"], [3, 16])
        self.assertEqual(sv["metas_mes"], {"2026-09": {"marcos": {"fat": 2000000, "novos": 0}}})  # 0 = sem meta
        erros = {
            "pesos": lambda c: c["supervisores"]["lista"][0]["pesos"].update(faturamento=0.5),
            "faixa repetida": lambda c: c["vendedores"].update(faixas=[{"min": 1, "valor": 1}, {"min": 1, "valor": 2}]),
            "sem faixa": lambda c: c["vendedores"].update(faixas=[]),
            "valor negativo": lambda c: c["vendedores"].update(faixas=[{"min": 1, "valor": -1}]),
            "nome vazio": lambda c: c["supervisores"]["lista"][0].update(nome="  "),
            "supervisor desconhecido": lambda c: c["supervisores"]["lista"].append({"id": "fulano"}),
            "supervisor repetido": lambda c: c["supervisores"]["lista"].append({"id": "marcos"}),
            "variável negativa": lambda c: c["supervisores"]["lista"][2].update(variavel=-1),
            "bônus abaixo de 100%": lambda c: c["supervisores"].update(bonus=[{"min": 0.95, "pct": 0.02}]),
            "trava acima de 100%": lambda c: c["supervisores"].update(trava=[{"min": 0.9, "pct": 1.5}]),
            "escala vazia": lambda c: c["supervisores"].update(escala_reativacao=[]),
            "escala antiga vazia": lambda c: c.update(supervisores=so_escala_antiga(c["supervisores"], [])),
            "escala acima de 500%": lambda c: c["supervisores"].update(escala_novos=[{"min": 1, "pct": 5.1}]),
            "escala repetida": lambda c: c["supervisores"].update(
                escala_faturamento=[{"min": 1, "pct": 1}, {"min": 1, "pct": 0.5}]),
            "devolução repetida": lambda c: c["supervisores"]["devolucao"].update(
                faixas=[{"ate": 0.01, "pct": 1}, {"ate": 0.01, "pct": 0.9}]),
            "clientes quebrados": lambda c: c["supervisores"].update(metas_mes={"2026-09": {"ronaldo": {"cli": 10.5}}}),
            "mês inválido": lambda c: c["supervisores"].update(metas_mes={"set/26": {"ronaldo": {"cli": 10}}}),
            "supervisor das metas": lambda c: c["supervisores"].update(metas_mes={"2026-09": {"fulano": {"cli": 1}}}),
            "dias sem compra": lambda c: c["supervisores"].update(dias_sem_compra=0),
            "meta padrão negativa": lambda c: c["supervisores"]["lista"][0]["metas_padrao"].update(novos=-1),
            "limite da inadimplência": lambda c: c["supervisores"]["lista"][2]["inadimplencia"].update(limite=2),
        }
        for nome, mudar in erros.items():
            c = padrao()
            mudar(c)
            with self.subTest(nome), self.assertRaises(ValueError):
                _valida(c)

    def test_inadimplencia_desligada(self):
        cfg = padrao()
        cfg["supervisores"]["lista"][2]["inadimplencia"] = None
        cfg["supervisores"]["lista"][0]["inadimplencia"] = {"valor": "300", "limite": "0.004"}
        lista = _valida(cfg)["supervisores"]["lista"]
        self.assertEqual((lista[0]["inadimplencia"], lista[2]["inadimplencia"]), ({"valor": 300, "limite": 0.004}, None))

    def test_versao_1(self):
        v = _valida(V1)
        s = v["supervisores"]
        self.assertEqual(v["versao"], 2)
        self.assertEqual([(x["nome"], x["meta_mix"]) for x in s["lista"]],
                         [("Marcos Vinicius", 0.5), ("Ronaldo", 0.6), ("Valdirene", 0.6)])
        self.assertEqual((s["produtos_fora_mix"], s["dias_inadimplencia"], s["motivos_vencido"]), ([32, 12551], 45, [3, 16]))
        # as metas trocadas do ES valem para os dois supervisores do estado
        self.assertEqual(s["metas_mes"], {"2026-09": {"marcos": {"fat": 2000000}, "ronaldo": {"cli": 990},
                                                      "valdirene": {"cli": 990}}})
        self.assertEqual((v["vendedores"], v["comissao"]),
                         (V1["vendedores"], {"motivos_brindes": [10, 16], "promotores": LIGACAO_PADRAO,
                                             "terceirizados": TERC_PADRAO}))
        self.assertEqual([x["variavel"] for x in s["lista"]], [6000, 6000, 9000])  # o resto vem do padrão
        sem_supervisores = {k: x for k, x in V1.items() if k != "supervisores"}
        self.assertEqual(_valida(sem_supervisores)["supervisores"], padrao()["supervisores"])
        sem_comissao = {k: x for k, x in V1.items() if k != "comissao"}
        self.assertEqual(_valida(sem_comissao)["comissao"],
                         {"motivos_brindes": [10, 11, 12, 16], "promotores": LIGACAO_PADRAO, "terceirizados": TERC_PADRAO})

    def test_comissao_nas_regras(self):
        com_padrao = {"motivos_brindes": [10, 11, 12, 16], "promotores": LIGACAO_PADRAO, "terceirizados": TERC_PADRAO}
        self.assertEqual(_valida(padrao())["comissao"], com_padrao)
        antiga = padrao()
        del antiga["comissao"]  # versão salva antes da aba Comissão
        self.assertEqual(_valida(antiga)["comissao"], com_padrao)
        antiga = padrao()
        del antiga["comissao"]["promotores"]  # salva antes da comissão de promotor: fica com a ligação do padrão
        del antiga["comissao"]["terceirizados"]  # e antes dos terceirizados: fica com a lista do padrão
        antiga["comissao"]["motivos_brindes"] = [16]
        self.assertEqual(_valida(antiga)["comissao"], {"motivos_brindes": [16], "promotores": LIGACAO_PADRAO,
                                                       "terceirizados": TERC_PADRAO})
        # os oito do supervisor TERCEIROS no ERP e os PJ Rubens ES (124) e Franquelin R13 (113)
        self.assertEqual(TERC_PADRAO, [2, 61, 62, 85, 103, 105, 106, 113, 120, 124])
        cfg = padrao()
        cfg["comissao"]["terceirizados"] = ["124", 85, 85]
        self.assertEqual(_valida(cfg)["comissao"]["terceirizados"], [85, 124])  # números, em ordem, sem repetir
        cfg["comissao"]["terceirizados"] = []
        self.assertEqual(_valida(cfg)["comissao"]["terceirizados"], [])  # ninguém vai para o total à parte
        for ruim in (["Rubens"], [None], list(range(1, 400))):
            cfg["comissao"]["terceirizados"] = ruim
            with self.subTest(ruim=str(ruim)[:20]), self.assertRaises(ValueError):
                _valida(cfg)
        # os "… VENDA CALL CENTER" e as promotoras Jamille e Michele, cada um com o seu vendedor
        self.assertEqual({x["promotor"]: x["vendedor"] for x in LIGACAO_PADRAO}[89], 149)  # Samira
        self.assertEqual(len(LIGACAO_PADRAO), 14)
        cfg = padrao()
        cfg["comissao"]["motivos_brindes"] = ["16", 12, 16]
        self.assertEqual(_valida(cfg)["comissao"]["motivos_brindes"], [12, 16])
        cfg["comissao"]["motivos_brindes"] = []
        self.assertEqual(_valida(cfg)["comissao"]["motivos_brindes"], [])  # nenhum brinde desconta
        cfg["comissao"]["motivos_brindes"] = ["vencido"]
        with self.assertRaises(ValueError):
            _valida(cfg)
        cfg = padrao()
        cfg["comissao"]["promotores"] = [{"promotor": "89", "vendedor": 149}, {"promotor": 70, "vendedor": "115"}]
        self.assertEqual(_valida(cfg)["comissao"]["promotores"],  # em ordem de promotor, como números
                         [{"promotor": 70, "vendedor": 115}, {"promotor": 89, "vendedor": 149}])
        cfg["comissao"]["promotores"] = []
        self.assertEqual(_valida(cfg)["comissao"]["promotores"], [])  # nenhum promotor entra
        for ruim in ([{"promotor": 89, "vendedor": 149}, {"promotor": 89, "vendedor": 151}],  # um promotor, dois vendedores
                     [{"promotor": "Samira", "vendedor": 149}], [{"promotor": 89}], {"89": 149}):
            cfg["comissao"]["promotores"] = ruim
            with self.assertRaises(ValueError):
                _valida(cfg)


class TestPremiacoes(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)

    def tearDown(self):
        self.calc.cache._con.close()
        self._tmp.cleanup()

    def montar(self, cfg=None, brindes=True, **kw):
        # Edir com meta de 1 cliente; o 150 com meta 0 fica fora. Um cache novo a cada montagem.
        pasta = Path(tempfile.mkdtemp(dir=self.pasta))
        self.calc = criar_calc(pasta, metas_cli={(SET, EDIR): 1, (SET, 150): 0}, brindes=brindes,
                               linhas_brindes=BRINDES if brindes else (), **kw)
        self.config = ConfigFixa(cfg)
        self.p = Premiacoes(self.calc, self.config, lambda: {ES: "Rubens", BA: "Thais", EDIR: "Edir"})
        return self.p

    def acrescentar(self, *comandos):
        """Grava no cache já aberto (fecha, grava e reabre)."""
        cache = self.calc.cache
        cache._con.close()
        con = duckdb.connect(str(cache.arquivo))
        for sql, linhas in comandos:
            con.executemany(sql, linhas)
        con.close()
        cache._abrir()

    def regras(self, mudar):
        """Troca as regras da página (mudar recebe o padrão e o altera)."""
        cfg = padrao()
        mudar(cfg["supervisores"])
        self.config.cfg = _valida(cfg)

    def cartoes(self, **kw) -> dict:
        return {c["id"]: c for c in self.p.supervisores("2026-09", **kw)["supervisores"]}

    # --- vendedores --------------------------------------------------------------------------
    def test_vendedores(self):
        r = self.montar().calcular("vendedores")
        self.assertEqual((r["mes"]["valor"], r["situacao"], r["abas"]),
                         ("2026-09", "final", ["vendedores", "supervisores", "comissao"]))
        linhas = {v["id"]: v for v in r["vendedores"]}
        self.assertEqual(set(linhas), {ES, BA, EDIR})  # o 150 tem meta 0
        es, ba, edir = linhas[ES], linhas[BA], linhas[EDIR]
        # ES: clientes 1, 3 e o funcionário 7 (como em Metas, qualquer tipo de cliente conta) = 3 de 3
        self.assertEqual((es["meta"], es["atendidos"], es["pct"], es["premio"], es["proxima"]), (3, 3, 1.0, 350, None))
        self.assertEqual((ba["atendidos"], ba["pct"], ba["premio"], ba["faixa"]), (1, 0.5, 0, None))
        self.assertEqual(ba["proxima"], {"min": 0.91, "valor": 200, "faltam": 1})  # 91% de 2 = 1,82 -> 2 clientes
        self.assertEqual((edir["estado"], edir["equipe"], edir["premio"]), ("BA", "EDIR", 350))
        self.assertEqual(r["total"], {"meta": 6, "atendidos": 5, "pct": 5 / 6, "premio": 700, "vendedores": 3, "premiados": 2})

    def test_vendedores_do_acesso(self):
        p = self.montar()
        self.assertEqual([v["id"] for v in p.vendedores(permitidos={BA})["vendedores"]], [BA])
        r = p.calcular("vendedores", "2026-09", None, {"ES"})
        self.assertEqual([v["id"] for v in r["vendedores"]], [ES])
        self.assertEqual(r["abas"], ["vendedores", "supervisores", "comissao"])
        self.assertEqual(p.calcular("vendedores", None, {BA}, {"BA"})["abas"], ["vendedores", "comissao"])  # só alguns

    def test_meses(self):
        p = self.montar()
        self.assertEqual(p.meses(), [ler_mes("2026-09")])
        with self.assertRaises(ValueError):
            p.calcular("vendedores", "2026-08")
        with self.assertRaises(ValueError):
            p.calcular("gerentes")

    def test_faixas_editadas(self):
        cfg = padrao()
        cfg["vendedores"]["faixas"] = [{"min": 0.5, "valor": 80}]
        r = self.montar(cfg).vendedores()
        self.assertEqual({v["id"]: v["premio"] for v in r["vendedores"]}, {ES: 80, BA: 80, EDIR: 80})

    # --- supervisores ------------------------------------------------------------------------
    def test_supervisores(self):
        r = self.montar().calcular("supervisores", "2026-09")
        self.assertEqual([(c["id"], c["estado"]) for c in r["supervisores"]],
                         [("marcos", "BA"), ("ronaldo", "ES"), ("valdirene", "ES")])
        self.assertEqual((r["janela"]["rotulo"], r["corte_vencimento"], r["dias_sem_compra"], r["sem_brindes"]),
                         ("fev/26 a jul/26", "2026-09-01", 60, False))
        self.assertEqual([m["id"] for m in r["motivos_vencido"]], [3, 16])
        marcos, ronaldo, valdirene = r["supervisores"]
        self.assertEqual([x["id"] for x in marcos["indicadores"]], ["faturamento", "positivacao", "novos", "reativacao"])
        self.assertEqual([x["id"] for x in valdirene["indicadores"]],
                         ["faturamento", "mix", "positivacao", "novos", "reativacao"])
        # ES: vendas 1.500 (o funcionário 7 fica fora); desconta só a devolução de motivo 1 (100): a de vencido (50) e
        # os brindes não descontam. Vencido = 50 da devolução + 30 do brinde (a degustação e agosto ficam fora).
        k = ronaldo["contas"]
        self.assertEqual((k["vendas"], k["devolucoes"], k["liquido"]), (1500, 100, 1400))
        self.assertEqual((k["dev_vencido"], k["brindes_vencido"], k["vencido"]), (50, 30, 80))
        self.assertAlmostEqual(k["indice_vencido"], 80 / 1500)
        self.assertNotIn("pct_mix", k)  # o Ronaldo não tem mix
        self.assertEqual((valdirene["contas"]["liquido_mix"], valdirene["contas"]["liquido"]), (500, 1400))
        self.assertAlmostEqual(ind(valdirene, "mix")["realizado"], 500 / 1400)
        # positivação: clientes 1 e 3. Reativação: só o 1, que já tinha comprado antes das vendas do cache (o título de
        # venda de 05/09/2025; as vendas do cache começam em jan/26; os títulos de depois não contam); o 3 nunca tinha
        # comprado. Nenhum cadastro novo.
        self.assertEqual((k["positivacao"], k["novos"], k["reativacoes"]), (2, 0, 1))
        self.assertEqual([(c["nome"], c["anterior"], c["dias"], c["antes_das_vendas"])
                          for c in ronaldo["clientes"]["reativacoes"]], [("MERCADO DO JOAO", "2025-09-05", 362, True)])
        # metas: faturamento e clientes da soma dos vendedores, novos e reativação do padrão
        self.assertEqual([(x["id"], x["meta"]) for x in ronaldo["indicadores"]],
                         [("faturamento", 2000), ("positivacao", 3), ("novos", 40), ("reativacao", 20)])
        self.assertEqual((ind(ronaldo, "faturamento")["alcance"], ronaldo["trava"]["pct"], ronaldo["premio"]), (0.7, 0, 0))
        # BA: 5.400 de vendas − 250 de devolução (a cancelada fica fora); o cliente 2 voltou depois de 24 dias
        k = marcos["contas"]
        self.assertEqual((k["vendas"], k["liquido"], k["vencido"], k["indice_vencido"], k["reativacoes"]),
                         (5400, 5150, 0, 0, 0))
        self.assertAlmostEqual(ind(marcos, "faturamento")["alcance"], 5150 / 6000)
        self.assertEqual([v["id"] for v in marcos["vendedores"]], [BA])  # o Edir (terceiros) fica fora
        self.assertFalse(any("sem meta" in a for a in r["avisos"]))

    def test_conta_completa(self):
        p = self.montar()
        # um cliente novo no ES: cadastrado em 20/09, comprou R$ 100 em 21/09
        self.acrescentar(*cliente(20, ES, D(2026, 9, 20), [D(2026, 9, 21)]))
        self.regras(lambda s: s.update(metas_mes={"2026-09": {
            "valdirene": {"fat": 1500, "cli": 3, "novos": 1, "reativacao": 1},
            "marcos": {"fat": 5000, "cli": 1, "novos": 1, "reativacao": 1}}}))
        c = self.cartoes()
        v, ronaldo, marcos = c["valdirene"], c["ronaldo"], c["marcos"]
        # ES: vendas 1.600, líquido 1.500 (100%), mix 600 ÷ 1.500 = 40% (73% de 55%: nada), positivação 3,
        # 1 novo, 1 reativação; vencido 80 ÷ 1.600 = 5%: mantém 90%; inadimplência zero: + R$ 450
        self.assertEqual([(x["id"], x["pct"], x["parcela"]) for x in v["indicadores"]],
                         [("faturamento", 1.0, 3150), ("mix", 0, 0), ("positivacao", 1.0, 1350), ("novos", 1.0, 1350),
                          ("reativacao", 1.0, 1350)])
        self.assertEqual((v["conquistado"], v["trava"]["valor"], v["bonus"]["pct"], v["devolucao"]["pct"],
                          v["devolucao"]["total"], v["adicional"]["valor"], v["premio"]),
                         (7200, 7200, 0, 0.9, 6480, 450, 6930))  # 100% exato: sem bônus
        self.assertEqual((ind(v, "novos")["meta"], ind(v, "novos")["meta_auto"], ind(v, "novos")["ajustada"]), (1, 40, True))
        self.assertEqual([c["nome"] for c in v["clientes"]["novos"]], ["CLIENTE 20"])
        # o Ronaldo, na mesma carteira, fica com as metas automáticas: 1.500 de 2.000 = 75%, a trava zera
        self.assertEqual((ind(ronaldo, "faturamento")["meta"], ronaldo["premio"]), (2000, 0))
        # BA: 5.150 de 5.000 = 103% (100% e bônus de 2%), positivação 1 de 1, sem novos nem reativações
        self.assertEqual([(x["id"], x["parcela"]) for x in marcos["indicadores"]],
                         [("faturamento", 1800), ("positivacao", 1500), ("novos", 0), ("reativacao", 0)])
        self.assertEqual((marcos["conquistado"], marcos["bonus"]["pct"], marcos["devolucao"]["pct"], marcos["premio"]),
                         (3300, 0.02, 1.0, 3366))
        self.assertIsNone(marcos["adicional"])

    def test_faixas_de_cada_indicador_de_clientes(self):
        # O mesmo mês do test_conta_completa, com faixas próprias só para os novos: 100% da meta paga 50% da parcela.
        self.montar()
        self.acrescentar(*cliente(20, ES, D(2026, 9, 20), [D(2026, 9, 21)]))
        novos = [{"min": 0.5, "pct": 0.25}, {"min": 1.0, "pct": 0.5}]
        self.regras(lambda s: s.update(escala_novos=novos, metas_mes={"2026-09": {
            "valdirene": {"fat": 1500, "cli": 3, "novos": 1, "reativacao": 1}}}))
        r = self.p.supervisores("2026-09")
        v = {c["id"]: c for c in r["supervisores"]}["valdirene"]
        self.assertEqual([(x["id"], x["pct"], x["parcela"]) for x in v["indicadores"]],
                         [("faturamento", 1.0, 3150), ("mix", 0, 0), ("positivacao", 1.0, 1350), ("novos", 0.5, 675),
                          ("reativacao", 1.0, 1350)])
        self.assertEqual(ind(v, "novos")["faixa"], {"min": 1.0, "pct": 0.5})
        self.assertEqual(v["conquistado"], 7200 - 675)
        # a tela recebe as três escalas (para o "Como é calculado")
        self.assertEqual(set(r["escalas"]), {"escala_faturamento", *ESCALAS_CLIENTES, "trava", "bonus", "devolucao"})
        self.assertEqual(r["escalas"]["escala_novos"], novos)
        self.assertEqual(r["escalas"]["escala_positivacao"], REGRAS["escala_positivacao"])

    def test_liquido_pelas_regras_da_meta(self):
        p = self.montar(fora=(999,))
        c = self.cartoes()
        # o produto 999 marcado "fora" das metas sai das vendas e do líquido
        self.assertEqual((c["marcos"]["contas"]["vendas"], c["marcos"]["contas"]["liquido"]), (5000, 4750))
        metas = padrao_metas()
        metas["produtos"]["999"] = {"grupo": "fora", "categoria": None}
        metas["devolucoes"] = {"motivos": [1, 2, 3, 5, 6, 7, 8, 9], "ignorar_canceladas": False}
        self.calc.configuracao = ConfiguracaoFixa(metas)
        c = self.cartoes()
        self.assertEqual(c["ronaldo"]["contas"]["liquido"], 1350)  # com o motivo 3 nas regras da meta
        self.assertEqual(c["marcos"]["contas"]["liquido"], 5000 - 250 - 500)  # a cancelada desconta, como na meta
        self.assertTrue(p.supervisores("2026-09")["canceladas_descontam"])

    def test_mix_com_equivalencia(self):
        self.montar()
        self.regras(lambda s: s.update(produtos_fora_mix=[11469]))  # a venda do 3643 vira 11469
        k = self.cartoes()["valdirene"]["contas"]
        self.assertEqual(k["liquido_mix"], (1500 - 200) - 100)
        self.assertAlmostEqual(k["pct_mix"], 1200 / 1400)

    def test_vencido(self):
        self.montar()
        self.regras(lambda s: s.update(motivos_vencido=[3]))
        k = self.cartoes()["ronaldo"]["contas"]
        self.assertEqual((k["vencido"], k["brindes_vencido"]), (50, 0))
        self.calc.cache._con.close()
        r = self.montar(brindes=False).supervisores("2026-09")
        k = r["supervisores"][1]["contas"]
        self.assertEqual((r["sem_brindes"], k["vencido"]), (True, 50))
        self.assertTrue(any("brindes" in a for a in r["avisos"]))

    def test_novos(self):
        self.montar()
        self.acrescentar(
            *cliente(20, ES, D(2026, 9, 20), [D(2026, 9, 21)]),                 # conta
            *cliente(21, ES, D(2026, 9, 25), [D(2026, 9, 26)], inativo=1),      # conta, mesmo inativo hoje
            *cliente(22, ES, D(2026, 9, 28)),                                   # sem compra no mês
            *cliente(23, ES, D(2026, 8, 30), [D(2026, 9, 2)]),                  # cadastrado no mês anterior
            *cliente(24, EDIR, D(2026, 9, 10), [D(2026, 9, 11)]),               # carteira do Edir
            *cliente(25, 0, D(2026, 9, 10), [D(2026, 9, 11)], vendedor_da_venda=ES),  # sem vendedor na carteira
            *cliente(26, BA, D(2026, 9, 3), [D(2026, 9, 3)]),                   # BA, no mesmo dia
        )
        c = self.cartoes()
        novos = c["ronaldo"]["clientes"]["novos"]
        self.assertEqual([(x["nome"], x["cadastro"], x["compra"], x["inativo"]) for x in novos],
                         [("CLIENTE 20", "2026-09-20", "2026-09-21", False), ("CLIENTE 21", "2026-09-25", "2026-09-26", True)])
        self.assertEqual((c["ronaldo"]["contas"]["novos"], c["marcos"]["contas"]["novos"]), (2, 1))
        self.assertEqual(c["valdirene"]["contas"]["novos"], 2)  # o mesmo número para os dois do ES
        # o 23 não conta como reativação: cadastrado depois do início dos dados, comprou pela primeira vez
        self.assertNotIn("CLIENTE 23", [x["nome"] for x in c["ronaldo"]["clientes"]["reativacoes"]])

    def test_reativacao(self):
        self.montar()
        titulo = "INSERT INTO titulos_receber VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
        self.acrescentar(
            (VENDA, [(D(2026, 7, 4), ES, 1, "CLIENTE", 1), (D(2026, 7, 18), ES, 3, "CLIENTE", 1)]),
            *cliente(30, BA, D(2025, 3, 1), [D(2026, 6, 1), D(2026, 9, 5), D(2026, 9, 20)]),  # 96 dias; conta uma vez
            *cliente(31, BA, D(2025, 3, 1), [D(2026, 7, 20), D(2026, 9, 25)]),  # 67 dias até a compra (43 até o dia 1º)
            *cliente(32, BA, D(2015, 5, 5), [D(2026, 9, 10)]),  # nunca tinha comprado (sem venda nem título): não conta
            *cliente(33, BA, D(2026, 3, 1), [D(2026, 9, 12)]),  # cadastrado depois do início: 1ª compra, não conta
            *cliente(34, BA, D(2015, 5, 5), [D(2026, 9, 15)]),  # comprou antes das vendas do cache (o título de 2025)
            *cliente(35, BA, D(2025, 3, 1), [D(2026, 9, 18)]),  # só um título de depois do início: não é compra anterior
            (titulo, [(950, 34, BA, D(2025, 6, 1), D(2025, 6, 29), D(2025, 6, 29), 1, 300.0),
                      (951, 35, BA, D(2026, 3, 1), D(2026, 3, 29), D(2026, 3, 29), 1, 300.0)]),
        )
        c = self.cartoes()
        # ES: o cliente 1 voltou depois de exatamente 60 dias (04/07 a 02/09); o 3, de 59 (18/07 a 15/09): não conta
        self.assertEqual([(x["nome"], x["data"], x["dias"]) for x in c["ronaldo"]["clientes"]["reativacoes"]],
                         [("MERCADO DO JOAO", "2026-09-02", 60)])
        self.assertEqual([(x["nome"], x["anterior"], x["data"], x["dias"], x["antes_das_vendas"])
                          for x in c["marcos"]["clientes"]["reativacoes"]],
                         [("CLIENTE 30", "2026-06-01", "2026-09-05", 96, False),
                          ("CLIENTE 34", "2025-06-01", "2026-09-15", 471, True),
                          ("CLIENTE 31", "2026-07-20", "2026-09-25", 67, False)])
        self.assertEqual((c["marcos"]["contas"]["reativacoes"], c["valdirene"]["contas"]["reativacoes"]), (3, 1))
        self.regras(lambda s: s.update(dias_sem_compra=59))
        self.assertEqual(self.cartoes()["ronaldo"]["contas"]["reativacoes"], 2)
        # Sem os títulos no cache, só as vendas: o 1 do cache sintético, que só tinha o título de 2025, não aparece.
        self.calc.cache._con.close()
        r = self.montar(credito=False).supervisores("2026-09")
        self.assertEqual(r["supervisores"][1]["contas"]["reativacoes"], 0)
        self.assertTrue(any("na reativação" in a for a in r["avisos"]))

    def test_inadimplencia(self):
        p = self.montar()
        titulo = "INSERT INTO titulos_receber VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
        self.acrescentar(
            ("INSERT INTO vendas_clientes_itens VALUES (?, ?, ?, ?, ?, ?, ?)",
             [(D(2026, 3, 10), ES, 1, "CLIENTE", 27, 10000.0, 10.0)]),
            ("INSERT INTO devolucoes_clientes_itens VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
             [(D(2026, 3, 12), ES, 1, "CLIENTE", 27, 3, False, 500.0, 1.0)]),  # vencido: não desconta da base
            (titulo, [
                (901, 1, ES, D(2026, 3, 10), D(2026, 4, 10), None, 0, 40.0),     # em aberto e vencido: conta
                (902, 1, ES, D(2026, 7, 25), D(2026, 9, 5), None, 0, 500.0),     # vence depois de 01/09: fora
                (903, 1, ES, D(2026, 8, 2), D(2026, 8, 10), None, 0, 500.0),     # emitido fora da janela
                (904, 1, ES, D(2026, 3, 1), D(2026, 3, 5), D(2026, 3, 20), 1, 800.0),  # pago
            ]))
        self.regras(lambda s: s.update(metas_mes={"2026-09": {"valdirene": {"fat": 1400}}}))
        v = self.cartoes()["valdirene"]
        self.assertEqual((v["contas"]["inadimplente"], v["contas"]["liquido_6m"]), (40, 10000))
        self.assertAlmostEqual(v["contas"]["indice_inadimplencia"], 0.004)
        self.assertEqual((v["adicional"]["pago"], v["adicional"]["valor"], v["trava"]["pct"]), (True, 450, 1.0))
        self.assertNotIn("inadimplente", self.cartoes()["ronaldo"]["contas"])
        self.regras(lambda s: (s.update(metas_mes={"2026-09": {"valdirene": {"fat": 1400}}}),
                               s["lista"][2]["inadimplencia"].update(limite=0.003)))
        v = self.cartoes()["valdirene"]
        self.assertEqual((v["adicional"]["pago"], v["adicional"]["motivo"]), (False, "acima"))
        self.regras(lambda s: None)  # sem o ajuste: 1.400 de 2.000, a trava zera e o adicional não é pago
        v = self.cartoes()["valdirene"]
        self.assertEqual((v["adicional"]["motivo"], v["premio"]), ("trava", 0))
        self.calc.cache._con.close()
        r = self.montar(credito=False).supervisores("2026-09")
        v = r["supervisores"][2]
        self.assertEqual((v["contas"]["indice_inadimplencia"], v["adicional"]["motivo"]), (None, "trava"))
        self.assertTrue(any("títulos a receber" in a for a in r["avisos"]))

    def test_metas(self):
        p = self.montar()
        self.regras(lambda s: (s.update(metas_mes={"2026-09": {"ronaldo": {"novos": 5, "reativacao": 0, "cli": 2}}}),
                               s["lista"][0]["metas_padrao"].update(novos=None)))
        r = p.supervisores("2026-09")
        c = {x["id"]: x for x in r["supervisores"]}
        novos = ind(c["ronaldo"], "novos")
        self.assertEqual((novos["meta"], novos["meta_auto"], novos["ajustada"]), (5, 40, True))
        reat = ind(c["ronaldo"], "reativacao")
        self.assertEqual((reat["meta"], reat["sem_meta"], reat["alcance"], reat["parcela"]), (0, True, None, 0))  # 0 = sem meta
        self.assertEqual((ind(c["ronaldo"], "positivacao")["meta"], ind(c["valdirene"], "positivacao")["meta"]), (2, 3))
        self.assertTrue(ind(c["marcos"], "novos")["sem_meta"])
        self.assertTrue(any(a.startswith("Ronaldo: sem meta de reativação de clientes") for a in r["avisos"]))
        self.assertTrue(any(a.startswith("Marcos: sem meta de ativação de clientes novos") for a in r["avisos"]))
        self.assertEqual(p.config_dados("2026-09")["automatico"],
                         {"marcos": {"fat": 6000, "cli": 2}, "ronaldo": {"fat": 2000, "cli": 3},
                          "valdirene": {"fat": 2000, "cli": 3}})

    def test_supervisores_do_acesso(self):
        p = self.montar()
        self.assertEqual(p.estados_supervisor(None, None), ["BA", "ES"])
        self.assertEqual(p.estados_supervisor(None, {"ES", "EDIR"}), ["ES"])
        self.assertEqual(p.estados_supervisor({ES}, None), [])
        self.assertEqual([c["id"] for c in p.calcular("supervisores", None, None, {"BA", "EDIR"})["supervisores"]],
                         ["marcos"])
        self.assertEqual([c["id"] for c in p.calcular("supervisores", None, None, {"ES"})["supervisores"]],
                         ["ronaldo", "valdirene"])
        with self.assertRaises(PermissionError):
            p.calcular("supervisores", None, {ES}, {"ES"})
        with self.assertRaises(PermissionError):
            p.calcular("supervisores", None, None, {"EDIR"})

    def test_abas_e_supervisores_liberados_para_a_pessoa(self):
        p = self.montar()
        # só o quadro liberado (o Ronaldo), com os mesmos números de quando todos aparecem
        r = p.calcular("supervisores", "2026-09", None, None, ["vendedores", "supervisores"], ["ronaldo"])
        self.assertEqual(([c["id"] for c in r["supervisores"]], r["abas"]), (["ronaldo"], ["vendedores", "supervisores"]))
        todos = self.cartoes()
        self.assertEqual((r["supervisores"][0]["premio"], r["supervisores"][0]["contas"]),
                         (todos["ronaldo"]["premio"], todos["ronaldo"]["contas"]))
        self.assertEqual([c["id"] for c in p.calcular("supervisores", "2026-09", None, None, None,
                                                      ["valdirene", "marcos"])["supervisores"]], ["marcos", "valdirene"])
        # sem aba no pedido: a primeira do acesso
        self.assertEqual(p.calcular(None, "2026-09", None, None, ["supervisores"], ["valdirene"])["aba"], "supervisores")
        self.assertEqual(p.calcular(None, "2026-09")["aba"], "vendedores")
        # aba fora do acesso (a comissão nem chega a ser calculada)
        for aba in ("supervisores", "comissao"):
            with self.subTest(aba=aba), self.assertRaises(PermissionError):
                p.calcular(aba, "2026-09", None, None, ["vendedores"], [])
        with self.assertRaises(PermissionError) as e:  # nada escolhido ainda
            p.calcular(None, "2026-09", None, None, [], [])
        self.assertIn("nenhuma aba", str(e.exception))
        # o Marcos é da BA: com só a equipe do ES, o quadro dele não aparece, e a aba some
        r = p.calcular("vendedores", "2026-09", None, {"ES"}, ["vendedores", "supervisores"], ["marcos"])
        self.assertEqual(r["abas"], ["vendedores"])
        with self.assertRaises(PermissionError) as e:
            p.calcular("supervisores", "2026-09", None, {"ES"}, ["vendedores", "supervisores"], ["marcos"])
        self.assertIn("aba Supervisores", str(e.exception))
        # com só alguns vendedores, a aba dos supervisores não aparece mesmo liberada
        with self.assertRaises(PermissionError) as e:
            p.calcular("supervisores", "2026-09", {ES}, None, ["vendedores", "supervisores"], ["ronaldo"])
        self.assertIn("carteira inteira do estado", str(e.exception))

    @unittest.skipUnless(TEM_FPDF and TEM_PYPDF, "precisa do fpdf2 e do pypdf")
    def test_pdf_das_tabelas(self):
        p = self.montar()
        conteudo, nome = p.pdf("vendedores", "2026-09")
        self.assertEqual((conteudo[:5], nome), (b"%PDF-", "Premiação dos vendedores - Setembro de 2026.pdf"))
        texto = texto_pdf(conteudo)
        for trecho in ("Premiação dos vendedores · Setembro de 2026", "Mês fechado", "Rubens", "Thais", "R$ 700,00",
                       "faixa máxima", "falta 1 cliente para R$ 200,00", "a partir de 91% da meta: R$ 200,00", "2 de 3"):
            self.assertIn(trecho, texto)
        # os supervisores: só os quadros liberados, com a tabela dos indicadores
        conteudo, nome = p.pdf("supervisores", "2026-09", None, None, ["supervisores"], ["ronaldo", "marcos"])
        texto = texto_pdf(conteudo)
        self.assertEqual(nome, "Premiação dos supervisores - Setembro de 2026.pdf")
        for trecho in ("Marcos · BA", "Ronaldo · ES", "Faturamento líquido", "Parcelas conquistadas", "A receber"):
            self.assertIn(trecho, texto)
        self.assertNotIn("Valdirene", texto)
        # o mesmo acesso da página: aba fora dele não sai em PDF
        with self.assertRaises(PermissionError):
            p.pdf("supervisores", "2026-09", None, None, ["vendedores"], [])
        # sem ninguém na tabela, o PDF diz isso
        self.assertIn("Nenhum vendedor do seu acesso", texto_pdf(p.pdf("vendedores", "2026-09", {999})[0]))

    def test_regras_da_versao_1(self):
        p = self.montar(V1)  # salvas antes dos regulamentos novos: as três abas abrem
        self.assertEqual(len(p.vendedores()["vendedores"]), 3)
        c = self.cartoes()
        self.assertEqual((c["marcos"]["nome"], ind(c["marcos"], "faturamento")["meta"]), ("Marcos Vinicius", 2000000))
        self.assertEqual((ind(c["ronaldo"], "positivacao")["meta"], ind(c["valdirene"], "positivacao")["meta"]), (990, 990))

    def test_config_dados(self):
        c = self.montar().config_dados()
        self.assertEqual((c["mes"]["valor"], c["config"], c["padrao"]), ("2026-09", _valida(padrao()), padrao()))
        self.assertIn({"id": 3, "nome": "VENCIDO"}, c["motivos"])
        produtos = {p["id"]: p["nome"] for p in c["produtos"]}
        self.assertEqual(produtos[32], "QUEIJO MUSSARELA 4KG")
        self.assertIn(12551, produtos)  # na lista, mesmo sem venda


class TestCentavos(unittest.TestCase):
    def test_centavos(self):
        # meio centavo para cima, como em dinheiro, mesmo quando a conta em binário dá 2,8349999…
        self.assertEqual([centavos(x) for x in (94.5 * 3 / 100, 1.575, 2.565, 2.025, -2.835, 0.0049999, 0.1 + 0.2)],
                         [2.84, 1.58, 2.57, 2.03, -2.84, 0.0, 0.3])
        self.assertEqual(round(94.5 * 3 / 100, 2), 2.83)  # o round() do Python erraria


class TestComissao(unittest.TestCase):
    """Setembro/26: o Rubens (ES) e a Thais (BA). Devoluções do cache sintético: ES 100 de mussarela (motivo 1) e 50 de
    manteiga (motivo 3), BA 250 de mussarela (e 500 cancelada)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)

    def tearDown(self):
        self.calc.cache._con.close()
        self._tmp.cleanup()

    def montar(self, cfg=None, comissao=True, brindes=True, promotores=False, comissao_promotores=True,
               vendedores_extras=(), terceirizados=(), vendas_extras=(), devolucoes_notas=True):
        """promotores: com as vendas, devoluções e brindes de VENDAS_PROMOTORES. terceirizados: a lista da comissão
        (vazia por padrão aqui: o ES dos testes, o 124, está no padrão da página)."""
        pasta = Path(tempfile.mkdtemp(dir=self.pasta))  # um cache novo a cada montagem
        self.calc = criar_calc(pasta, brindes=brindes, linhas_brindes=[*BRINDES, BRINDE_SEM_PCT] if brindes else (),
                               comissao=comissao, linhas_comissao=COMISSAO_VENDAS, percentuais=PERCENTUAIS,
                               comissao_promotores=comissao_promotores,
                               linhas_promotores=VENDAS_PROMOTORES if promotores else (),
                               percentuais_promotores=PERCENTUAIS_PROMOTORES, promotores=PROMOTORES,
                               vendedores_extras=vendedores_extras, vendas_extras=vendas_extras,
                               devolucoes_notas=devolucoes_notas)
        cfg = copy.deepcopy(cfg) if cfg else padrao()
        cfg.setdefault("comissao", {})["terceirizados"] = list(terceirizados)
        self.p = Premiacoes(self.calc, ConfigFixa(cfg), lambda: {ES: "Rubens", BA: "Thais", EDIR: "Edir"})
        return self.p

    def test_comissao(self):
        r = self.montar().calcular("comissao", "2026-09")
        self.assertEqual((r["aba"], r["situacao"], r["abas"]), ("comissao", "final", ["vendedores", "supervisores", "comissao"]))
        linhas = {v["id"]: v for v in r["vendedores"]}
        self.assertEqual(set(linhas), {ES, BA})  # o Edir e o terceiro ficam fora
        es, ba = linhas[ES], linhas[BA]
        # ES: a comissão gravada (10 + 0 + 4), não a tabela de hoje; o funcionário fica fora
        self.assertEqual((es["estado"], es["vendido"], es["comissao_vendas"]), ("ES", 1500, 14))
        self.assertAlmostEqual(es["pct"], 14 / 1500)
        # devoluções de todos os motivos × % de hoje: 100 × 2% + 50 × 3%; brinde vencido 30 × 3% (a degustação não conta)
        self.assertEqual((es["devolvido"], es["desc_devolucoes"], es["brindes"], es["desc_brindes"], es["a_pagar"]),
                         (150, 3.5, 30, 0.9, 9.6))
        prod = {p["id"]: p for p in es["produtos"]}
        self.assertEqual([p["id"] for p in es["produtos"]], [32, 3643, 27])  # pela comissão
        self.assertEqual((prod[32]["pct"], prod[32]["pct_tabela"], prod[32]["liquido"]), (0.01, 0.02, 8))
        self.assertAlmostEqual(prod[27]["liquido"], -2.4)  # vendida sem comissão e devolvida a 3%
        self.assertEqual((prod[3643]["pct_tabela"], prod[3643]["sem_pct"]), (None, False))  # sem desconto a fazer
        # BA: a devolução cancelada não conta; o brinde do produto sem % na tabela não desconta
        self.assertEqual((ba["vendido"], ba["comissao_vendas"], ba["desc_devolucoes"], ba["brindes"], ba["desc_brindes"],
                          ba["a_pagar"], ba["sem_pct"]), (5400, 75, 3.75, 40, 0, 71.25, 40))
        self.assertTrue(next(p for p in ba["produtos"] if p["id"] == 999)["sem_pct"])
        t = r["total"]
        self.assertEqual((t["vendido"], t["comissao_vendas"], t["desc_devolucoes"], t["desc_brindes"], t["a_pagar"],
                          t["vendedores"]), (6900, 89, 7.25, 0.9, 80.85, 2))
        self.assertEqual(r["por_estado"], [{"estado": "BA", "vendedores": 1, "a_pagar": 71.25},
                                           {"estado": "ES", "vendedores": 1, "a_pagar": 9.6}])
        self.assertEqual([m["id"] for m in r["motivos_brindes"]], [10, 11, 12, 16])
        self.assertTrue(any("R$ 40,00" in a and "não descontam" in a for a in r["avisos"]))

    def test_motivos_dos_brindes(self):
        cfg = padrao()
        cfg["comissao"]["motivos_brindes"] = [16, 26]  # vencido e degustação
        es = next(v for v in self.montar(cfg).comissao("2026-09")["vendedores"] if v["id"] == ES)
        self.assertEqual((es["brindes"], es["desc_brindes"]), (50, 1.3))  # 30 × 3% + 20 × 2%
        self.calc.cache._con.close()
        cfg["comissao"]["motivos_brindes"] = []
        es = next(v for v in self.montar(cfg).comissao("2026-09")["vendedores"] if v["id"] == ES)
        self.assertEqual((es["brindes"], es["desc_brindes"], es["a_pagar"]), (0, 0, 10.5))

    def test_comissao_do_acesso(self):
        p = self.montar()
        self.assertEqual([v["id"] for v in p.comissao("2026-09", {BA})["vendedores"]], [BA])
        self.assertEqual([v["id"] for v in p.comissao("2026-09", None, {"ES", "EDIR"})["vendedores"]], [ES])
        self.assertEqual(p.comissao("2026-09", None, {"EDIR"})["vendedores"], [])
        self.assertEqual(p.calcular("comissao", "2026-09", {ES}, {"ES"})["abas"], ["vendedores", "comissao"])

    def test_meses(self):
        p = self.montar()
        r = p.comissao("2026-08")  # sem META CLIENTE em agosto: a comissão vale assim mesmo
        # o Rubens não vendeu em agosto, mas o brinde vencido de 70 × 3% desconta
        self.assertEqual([(v["id"], v["comissao_vendas"], v["a_pagar"]) for v in r["vendedores"]],
                         [(ES, 0, -2.1), (BA, 60, 60)])
        self.assertEqual(r["meses"][0]["valor"], "2026-09")
        self.assertEqual(r["meses"][-1]["valor"], "2026-01")  # do início dos dados
        self.assertEqual(p.comissao()["mes"]["valor"], "2026-09")  # o mês dos dados
        with self.assertRaises(ValueError):
            p.comissao("2026-10")
        with self.assertRaises(ValueError):
            p.vendedores("2026-08")  # a aba Vendedores segue só com os meses com meta

    def test_a_pagar_negativo(self):
        p = self.montar()
        cache = self.calc.cache
        cache._con.close()
        con = duckdb.connect(str(cache.arquivo))
        con.execute("INSERT INTO devolucoes_clientes_itens VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [D(2026, 9, 25), ES, 1, "CLIENTE", 32, 2, False, 1000.0, 1.0])
        con.close()
        cache._abrir()
        es = next(v for v in p.comissao("2026-09")["vendedores"] if v["id"] == ES)
        self.assertEqual((es["desc_devolucoes"], es["a_pagar"]), (23.5, -10.4))  # 3,5 + 1000 × 2%; 14 − 23,5 − 0,9

    @unittest.skipUnless(TEM_FPDF and TEM_PYPDF, "precisa do fpdf2 e do pypdf")
    def test_pdf_da_comissao(self):
        conteudo, nome = self.montar().pdf("comissao", "2026-09")
        self.assertEqual(nome, "Comissão dos vendedores - Setembro de 2026.pdf")
        texto = texto_pdf(conteudo)
        for trecho in ("Comissão dos vendedores · Setembro de 2026", "Rubens", "Thais", "R$ 80,85", "R$ 71,25",
                       "BA: 1 vendedor, R$ 71,25", "Observações", "não descontam"):
            self.assertIn(trecho, texto)
        self.assertNotIn("3643", texto)  # nada de código de produto
        # os brindes que descontam, pelo nome (como na página), nunca pelo código do motivo
        self.assertEqual(premiacoes_pdf.rotulo_brindes([{"id": 10, "nome": "BRINDE - DANIFICADO, PROBLEMA NA PRODUÇÃO"},
                                                        {"id": 16, "nome": "BRINDE - VENCIDO"}]), "danificados e vencidos")
        self.assertEqual(premiacoes_pdf.rotulo_brindes([{"id": 16, "nome": "BRINDE - VENCIDO"},
                                                        {"id": 26, "nome": "BRINDE - DEGUSTAÇÃO"}]),
                         "dos motivos vencido e degustação")

    def ligar(self, *pares):
        cfg = padrao()
        cfg["comissao"]["promotores"] = [{"promotor": p, "vendedor": v} for p, v in pares]
        return cfg

    def test_comissao_de_promotor(self):
        # o 89 recebe pelo Rubens (ES) e a 70 pela Thais (BA)
        r = self.montar(self.ligar((89, ES), (70, BA)), promotores=True).comissao("2026-09")
        linhas = {v["id"]: v for v in r["vendedores"]}
        es, ba = linhas[ES], linhas[BA]
        self.assertEqual(len(es["promotores"]), 1)
        sam = es["promotores"][0]
        # a gravada (18 + 0; o funcionário fica fora); devolução 100 × 3% de hoje (a cancelada não); o brinde vencido de
        # manteiga não desconta (o promotor não tem % para ela) e a degustação não é dos motivos
        self.assertEqual((sam["nome"], sam["vendido"], sam["comissao"], sam["devolvido"], sam["desc_devolucoes"],
                          sam["brindes"], sam["desc_brindes"], sam["sem_pct"], sam["liquido"]),
                         ("Samira - Venda Call Center", 700, 18, 100, 3, 20, 0, 20, 15))
        self.assertAlmostEqual(sam["pct"], 18 / 700)
        # na linha do Rubens: a das vendas não muda; a de promotor soma, e os descontos juntam os dois
        self.assertEqual((es["vendido"], es["comissao_vendas"], es["comissao_promotor"], es["devolvido"],
                          es["desc_devolucoes"], es["brindes"], es["desc_brindes"], es["a_pagar"], es["sem_pct"]),
                         (1500, 14, 18, 250, 6.5, 50, 0.9, 24.6, 20))
        self.assertEqual((ba["comissao_vendas"], ba["comissao_promotor"], ba["a_pagar"]), (75, 10, 81.25))
        self.assertEqual([p["nome"] for p in ba["promotores"]], ["Michele Promotor"])
        t = r["total"]
        self.assertEqual((t["comissao_vendas"], t["comissao_promotor"], t["a_pagar"], t["sem_pct"]), (89, 28, 105.85, 60))
        self.assertEqual(r["por_estado"], [{"estado": "BA", "vendedores": 1, "a_pagar": 81.25},
                                           {"estado": "ES", "vendedores": 1, "a_pagar": 24.6}])
        self.assertFalse(r["sem_comissao_promotores"])
        self.assertTrue(any("R$ 60,00" in a and "2 produtos" in a and "promotor" in a for a in r["avisos"]))
        # agosto: só a venda daquele mês
        es = next(v for v in self.p.comissao("2026-08")["vendedores"] if v["id"] == ES)
        self.assertEqual((es["comissao_promotor"], es["a_pagar"]), (9, 6.9))  # 9 − o brinde vencido de 70 × 3%

    def test_promotor_so_com_a_ligacao(self):
        # sem ligação, nada de promotor; com a do padrão (89 → Samira), ela entra só com a comissão de promotor
        r = self.montar(self.ligar(), promotores=True).comissao("2026-09")
        self.assertEqual([(v["id"], v["comissao_promotor"], v["promotores"]) for v in r["vendedores"]],
                         [(ES, 0, []), (BA, 0, [])])
        self.assertEqual(next(v for v in r["vendedores"] if v["id"] == ES)["a_pagar"], 9.6)  # como antes
        self.calc.cache._con.close()
        r = self.montar(promotores=True, vendedores_extras=[(SAMIRA, "SAMIRA - ES", 3, "VALDIRENE", 0)]).comissao("2026-09")
        sam = next(v for v in r["vendedores"] if v["id"] == SAMIRA)
        self.assertEqual((sam["estado"], sam["vendido"], sam["comissao_vendas"], sam["pct"], sam["comissao_promotor"],
                          sam["a_pagar"], sam["produtos"]), ("ES", 0, 0, None, 18, 15, []))
        # a vendedora do acesso: a comissão de promotor vai junto com ela
        self.assertEqual([v["id"] for v in self.p.comissao("2026-09", {SAMIRA})["vendedores"]], [SAMIRA])
        self.assertEqual(self.p.comissao("2026-09", {ES})["total"]["comissao_promotor"], 0)

    def test_sem_comissao_de_promotor(self):
        # PC com o código anterior: a aba sai só com a comissão das vendas e avisa
        r = self.montar(self.ligar((89, ES)), comissao_promotores=False).comissao("2026-09")
        es = next(v for v in r["vendedores"] if v["id"] == ES)
        self.assertEqual((r["sem_comissao_promotores"], es["comissao_promotor"], es["a_pagar"]), (True, 0, 9.6))
        self.assertTrue(any("comissão de promotor ainda não chegou" in a for a in r["avisos"]))

    def test_config_dos_promotores(self):
        p = self.montar(self.ligar((89, ES), (77, 9999)), promotores=True,
                        vendedores_extras=[(SAMIRA, "SAMIRA - ES", 3, "VALDIRENE", 0),
                                           (150, "VENDEDOR INATIVO", 3, "VALDIRENE", 1)])
        c = p.config_dados()
        prom = {x["id"]: x for x in c["promotores"]}
        # os ligados, os do padrão (mesmo sem nome no cache) e os com comissão no último ano, pela comissão
        self.assertEqual((prom[89]["nome"], prom[89]["comissao_12m"]), ("Samira - Venda Call Center", 27))
        self.assertEqual((prom[77]["comissao_12m"], prom[70]["comissao_12m"], prom[111]["nome"]), (4, 10, "Promotor 111"))
        self.assertEqual(c["promotores"][0]["id"], 89)
        # quem pode receber: BA e ES ativos, mais os já ligados (o 9999 nem existe no cache: fica de fora da lista)
        vend = {x["id"] for x in c["vendedores_comissao"]}
        self.assertTrue({ES, BA, SAMIRA} <= vend)
        self.assertNotIn(150, vend)  # inativo
        self.assertNotIn(EDIR, vend)
        self.assertFalse(c["sem_comissao_promotores"])

    @unittest.skipUnless(TEM_FPDF and TEM_PYPDF, "precisa do fpdf2 e do pypdf")
    def test_pdf_com_promotor(self):
        conteudo, _ = self.montar(self.ligar((89, ES)), promotores=True).pdf("comissao", "2026-09")
        texto = texto_pdf(conteudo)
        for trecho in ("Como promotor", "R$ 18,00", "R$ 24,60"):
            self.assertIn(trecho, texto)

    def test_sem_comissao_ou_sem_brindes(self):
        with self.assertRaises(RuntimeError):
            self.montar(comissao=False).comissao("2026-09")
        self.calc.cache._con.close()
        r = self.montar(brindes=False).comissao("2026-09")
        es = next(v for v in r["vendedores"] if v["id"] == ES)
        self.assertTrue(r["sem_brindes"])
        self.assertEqual((es["desc_brindes"], es["a_pagar"]), (0, 10.5))
        self.assertTrue(any("brindes ainda não chegaram" in a for a in r["avisos"]))

    # --- terceirizados e PJ -----------------------------------------------------------------------------------------
    # O Edir (85) e um terceiro sem equipe (501): a comissão é a de COMISSAO_VENDAS (Edir 700 com 70; 501 100 com 15) e
    # as quantidades, as das vendas (Edir 35 kg de mussarela, na apoio; 501 5 kg, aqui).
    VENDAS_TERC = [(D(2026, 9, 6), 501, 8, "CLIENTE", 32, 100.0, 5.0),
                   (D(2026, 9, 7), EDIR, 9, "FUNCIONARIO", 27, 50.0, 2.0)]  # funcionário: fora
    # (emissão, entrada, vendedor, tipo, produto, cancelada, valor, quantidade)
    DEVOLUCOES_TERC = [
        (D(2026, 9, 20), D(2026, 10, 2), EDIR, "CLIENTE", 32, False, 100.0, 5.0),  # nota de setembro, entrada em outubro
        (D(2026, 8, 28), D(2026, 9, 3), EDIR, "CLIENTE", 32, False, 40.0, 2.0),    # nota de agosto: fora
        (D(2026, 9, 21), D(2026, 9, 21), 501, "CLIENTE", 32, True, 60.0, 3.0),     # cancelada: fora
        (D(2026, 9, 22), D(2026, 9, 22), 501, "FUNCIONARIO", 32, False, 20.0, 1.0),  # funcionário: fora
        (D(2026, 9, 23), D(2026, 9, 23), EDIR, "CLIENTE", 27, False, 30.0, 1.0),   # manteiga, que eles não venderam
    ]

    def devolver(self, linhas, notas=True):
        """Acrescenta as devoluções às do cache (e às notas, quando o cache as tem)."""
        cache = self.calc.cache
        cache._con.close()
        con = duckdb.connect(str(cache.arquivo))
        for k, (emissao, entrada, v, t, p, cc, val, q) in enumerate(linhas, 900):
            con.execute("INSERT INTO devolucoes_clientes_itens VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        [entrada, v, 4, t, p, 2, cc, val, q])
            if notas:
                con.execute(f"INSERT INTO devolucoes_notas VALUES ({', '.join('?' * 13)})",
                            [k, str(k), "1", emissao, entrada, v, 4, t, cc, p, 2, val, q])
        con.close()
        cache._abrir()

    def montar_terc(self, **kw):
        notas = kw.pop("devolucoes_notas", True)
        p = self.montar(terceirizados=kw.pop("terceirizados", [EDIR, 501]), vendas_extras=self.VENDAS_TERC,
                        devolucoes_notas=notas, **kw)
        self.devolver(self.DEVOLUCOES_TERC, notas)
        return p

    def test_terceirizados(self):
        r = self.montar_terc().calcular("comissao", "2026-09")
        self.assertEqual([v["id"] for v in r["vendedores"]], [ES, BA])  # a tabela dos vendedores não muda
        self.assertEqual(r["total"]["a_pagar"], 80.85)
        t = r["terceirizados"]
        self.assertEqual(len(t["produtos"]), 1)  # a manteiga só voltou (e a venda dela foi a funcionário)
        m = t["produtos"][0]
        # 35 + 5 kg; 700 + 100; 70 + 15 de comissão; devolvida: só a nota de setembro (pela data da nota)
        self.assertEqual((m["id"], m["nome"], m["unidade"], m["quantidade"], m["vendido"], m["preco_medio"],
                          m["devolvida"], m["comissao"]), (32, "QUEIJO MUSSARELA 4KG", "KG", 40, 800, 20, 5, 85))
        self.assertAlmostEqual(m["por_unidade"], 85 / 35)
        # o total é a comissão, sem desconto das devoluções nem dos brindes
        self.assertEqual(t["total"], {"vendido": 800, "comissao": 85, "produtos": 1})
        self.assertEqual(t["vendedores"], [{"id": EDIR, "nome": "Edir", "vendeu": True},
                                           {"id": 501, "nome": "Vendedor 501", "vendeu": True}])
        self.assertFalse(t["sem_devolucoes_notas"])

    def test_terceirizados_sem_as_notas(self):
        # PC com o código anterior: a devolvida vai pela data de entrada, e a página avisa
        r = self.montar_terc(devolucoes_notas=False).comissao("2026-09")
        m = r["terceirizados"]["produtos"][0]
        self.assertEqual((m["devolvida"], m["comissao"]), (2, 85))  # a de entrada em setembro (nota de agosto)
        self.assertAlmostEqual(m["por_unidade"], 85 / 38)
        self.assertTrue(r["terceirizados"]["sem_devolucoes_notas"])
        self.assertTrue(any("data de entrada, e não pela data da nota" in a for a in r["avisos"]))

    def test_comissao_por_unidade_sem_quantidade(self):
        p = self.montar_terc()
        self.devolver([(D(2026, 9, 24), D(2026, 9, 24), 501, "CLIENTE", 32, False, 700.0, 35.0)])  # voltou tudo
        m = p.comissao("2026-09")["terceirizados"]["produtos"][0]
        self.assertEqual((m["devolvida"], m["por_unidade"], m["comissao"]), (40, None, 85))

    def test_terceirizado_sai_da_lista(self):
        # o Rubens (ES) é PJ: sai da tabela dos vendedores e vai para o total; o promotor ligado a ele fica fora
        r = self.montar(self.ligar((89, ES), (70, BA)), promotores=True, terceirizados=[ES]).comissao("2026-09")
        self.assertEqual([(v["id"], v["comissao_promotor"], v["a_pagar"]) for v in r["vendedores"]], [(BA, 10, 81.25)])
        self.assertEqual((r["total"]["comissao_promotor"], r["por_estado"]),
                         (10, [{"estado": "BA", "vendedores": 1, "a_pagar": 81.25}]))
        t = r["terceirizados"]
        # em ordem de nome, como na planilha; a venda a funcionário fica fora
        self.assertEqual([(p["nome"], p["quantidade"], p["vendido"], p["devolvida"], p["comissao"]) for p in t["produtos"]],
                         [("BEBIDA LACTEA 540G", 20, 200, 0, 4), ("MANTEIGA 200G", 10, 300, 2, 0),
                          ("QUEIJO MUSSARELA 4KG", 50, 1000, 5, 10)])
        self.assertEqual([p["por_unidade"] for p in t["produtos"]][:2], [0.2, 0])
        self.assertAlmostEqual(t["produtos"][2]["por_unidade"], 10 / 45)
        self.assertEqual(t["total"], {"vendido": 1500, "comissao": 14, "produtos": 3})
        self.assertTrue(any("Samira - Venda Call Center em setembro de 2026 (R$ 18,00) fica fora da aba" in a
                            and "ligado a Rubens" in a for a in r["avisos"]))

    def test_terceirizados_do_acesso(self):
        p = self.montar_terc()
        self.assertIsNotNone(p.calcular("comissao", "2026-09")["terceirizados"])  # o administrador
        # o resumo soma todos os terceirizados: com uma lista de vendedores ou de equipes, não aparece (nem os avisos)
        for permitidos, equipes in (({BA}, None), (None, {"ES", "BA"}), ({EDIR}, None)):
            r = p.comissao("2026-09", permitidos, equipes)
            self.assertIsNone(r["terceirizados"])
            self.assertFalse(any("Terceirizados e PJ" in a for a in r["avisos"]))
        self.calc.cache._con.close()
        self.assertIsNone(self.montar(terceirizados=[]).comissao("2026-09")["terceirizados"])  # lista vazia

    def test_aviso_de_quem_falta(self):
        terceiro = [(501, "TERCEIRO NOVO", 8, "TERCEIROS", 0)]
        r = self.montar(terceirizados=[EDIR], vendedores_extras=terceiro).comissao("2026-09")
        self.assertTrue(any(a.startswith("Vendedor 501 é do supervisor TERCEIROS no ERP e vendeu em setembro de 2026")
                            for a in r["avisos"]))
        self.assertFalse(any("TERCEIROS" in a for a in self.p.comissao("2026-09", {BA})["avisos"]))
        self.calc.cache._con.close()
        r = self.montar(terceirizados=[EDIR, 501], vendedores_extras=terceiro).comissao("2026-09")
        self.assertFalse(any("supervisor TERCEIROS" in a for a in r["avisos"]))

    def test_config_dos_terceirizados(self):
        p = self.montar(terceirizados=[EDIR], vendedores_extras=[(501, "TERCEIRO NOVO", 8, "TERCEIROS", 0)])
        lista = p.config_dados()["terceirizaveis"]
        t = {x["id"]: x for x in lista}
        self.assertEqual(lista[0]["id"], EDIR)  # os marcados primeiro
        self.assertEqual((t[EDIR]["equipe"], t[EDIR]["comissao_12m"]), ("EDIR", 70))
        self.assertEqual((t[501]["terceiros_erp"], t[501]["equipe"], t[501]["comissao_12m"]), (True, None, 15))
        self.assertEqual((t[ES]["equipe"], t[BA]["equipe"]), ("ES", "BA"))  # quem tem comissão pode ser marcado
        self.assertEqual((t[2]["nome"], t[2]["comissao_12m"]), ("Vendedor 2", 0))  # os do padrão, mesmo sem dados

    @unittest.skipUnless(TEM_FPDF and TEM_PYPDF, "precisa do fpdf2 e do pypdf")
    def test_pdf_dos_terceirizados(self):
        p = self.montar_terc()
        texto = texto_pdf(p.pdf("comissao", "2026-09")[0])
        for trecho in ("Terceirizados e PJ", "Total: R$ 85,00", "QUEIJO MUSSARELA 4KG", "40,00 kg", "R$ 20,00",
                       "R$ 2,43", "Edir e Vendedor 501", "Terceirizados e PJ: R$ 85,00", "Rubens"):
            self.assertIn(trecho, texto)
        self.assertNotIn("Terceirizados", texto_pdf(p.pdf("comissao", "2026-09", {BA})[0]))

    @unittest.skipUnless(TEM_XLSX, "precisa do XlsxWriter")
    def test_excel_da_comissao(self):
        p = self.montar()
        conteudo, nome = p.excel("comissao", "2026-09")
        self.assertEqual(nome, "Comissão dos vendedores - Setembro de 2026.xlsx")
        folhas = planilhas_excel(conteudo)
        self.assertEqual(list(folhas), ["Comissão", "Por produto"])  # sem promotor nem terceirizados neste mês
        com = folhas["Comissão"]
        self.assertEqual(com[0][0], "Comissão dos vendedores · Setembro de 2026")
        self.assertEqual(linha_de(com, "Vendedor")[-1], "A pagar")
        # os números como números: vendido, comissão, % médio, promotor, devolvido, descontos, brindes e o a pagar
        rubens = linha_de(com, "Rubens")
        self.assertEqual(rubens[1], "ES")
        self.assertEqual([float(x) for x in rubens[2:4]], [1500, 14])
        self.assertAlmostEqual(float(rubens[4]), 14 / 1500)
        self.assertEqual([float(x) for x in rubens[6:]], [150, 3.5, 30, 0.9, 9.6])
        self.assertEqual(float(rubens[5]), 0)  # sem comissão de promotor: zero (o "—" da tela), para somar no Excel
        self.assertEqual(float(linha_de(com, "Thais")[-1]), 71.25)
        self.assertEqual(float(linha_de(com, "Total (2 vendedores)")[-1]), 80.85)
        self.assertTrue(any(ln and ln[0] and "BA: 1 vendedor, R$ 71,25" in ln[0] for ln in com))
        self.assertTrue(any(ln and ln[0] and ln[0].startswith("• ") and "não descontam" in ln[0] for ln in com))
        # por produto: os três do Rubens, e o brinde do produto sem % da Thais marcado
        prod = folhas["Por produto"]
        self.assertEqual(linha_de(prod, "Vendedor")[2:4], ["Produto", "Vendido"])
        self.assertEqual(sum(1 for ln in prod if ln and ln[0] == "Rubens"), 3)
        self.assertTrue(any(ln[0] == "Thais" and ln[8] == "sem % na tabela" for ln in prod if len(ln) > 8))
        liquido = sum(float(ln[11]) for ln in prod if ln and ln[0] == "Rubens")
        self.assertAlmostEqual(liquido, 9.6)  # o líquido dos produtos fecha com o a pagar (sem promotor)
        total = linha_de(prod, "Total")
        self.assertEqual((float(total[3]), float(total[5]), float(total[11])), (6900, 89, 80.85))  # o da Comissão
        self.assertFalse(any("3643" in str(c) for ln in prod for c in ln))  # nada de código de produto
        with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
            estilos = z.read("xl/styles.xml").decode()
            folha = z.read("xl/worksheets/sheet1.xml").decode()
        self.assertIn('formatCode="&quot;R$&quot; #,##0.00;-&quot;R$&quot; #,##0.00"', estilos)
        self.assertIn('formatCode="0.00%"', estilos)
        self.assertNotIn("<f>", folha)  # valores, não fórmulas
        self.assertIn("<autoFilter", folha)
        # o mesmo acesso da página; só a Comissão tem Excel
        self.assertEqual([ln[0] for ln in planilhas_excel(p.excel("comissao", "2026-09", {BA})[0])["Comissão"]
                          if ln and ln[0] in ("Rubens", "Thais")], ["Thais"])
        with self.assertRaises(ValueError):
            p.excel("vendedores", "2026-09")
        with self.assertRaises(PermissionError):
            p.excel("comissao", "2026-09", None, None, ["vendedores"], [])

    @unittest.skipUnless(TEM_XLSX, "precisa do XlsxWriter")
    def test_excel_com_promotor(self):
        conteudo, _ = self.montar(self.ligar((89, ES), (70, BA)), promotores=True).excel("comissao", "2026-09")
        folhas = planilhas_excel(conteudo)
        self.assertEqual(list(folhas), ["Comissão", "Por produto", "Como promotor"])
        rubens = linha_de(folhas["Comissão"], "Rubens")
        self.assertEqual((float(rubens[5]), float(rubens[-1])), (18, 24.6))
        sam = next(ln for ln in folhas["Como promotor"] if ln and ln[0] == "Rubens")
        self.assertEqual(sam[2], "Samira - Venda Call Center")
        self.assertEqual([float(x) for x in (sam[3], sam[5], sam[6], sam[8], sam[10], sam[11])], [700, 18, 100, 3, 15, 20])
        self.assertTrue(any(ln and ln[0] and "planilha Como promotor" in ln[0] for ln in folhas["Por produto"]))

    @unittest.skipUnless(TEM_XLSX, "precisa do XlsxWriter")
    def test_excel_dos_terceirizados(self):
        p = self.montar_terc()
        folhas = planilhas_excel(p.excel("comissao", "2026-09")[0])
        terc = folhas["Terceirizados e PJ"]
        m = linha_de(terc, "QUEIJO MUSSARELA 4KG")
        self.assertEqual(m[1], "kg")
        self.assertEqual([float(x) for x in m[2:7]], [40, 800, 20, 5, 85])
        self.assertAlmostEqual(float(m[7]), 85 / 35)
        self.assertEqual(float(linha_de(terc, "Total (1 produto)")[6]), 85)
        self.assertTrue(any(ln and ln[0] == "Entram: Edir e Vendedor 501." for ln in terc))
        self.assertTrue(any(ln and ln[0] and "Terceirizados e PJ (planilha à parte): R$ 85,00" in ln[0]
                            for ln in folhas["Comissão"]))
        # quem não vê todos os vendedores não recebe a planilha deles
        self.assertNotIn("Terceirizados e PJ", planilhas_excel(p.excel("comissao", "2026-09", {BA})[0]))

    # --- filtros de vendedor e de rota ------------------------------------------------------------------------------
    # Rotas do cache sintético: ROTA 1 (clientes 1 e 3, do Rubens), ROTA 2 (cliente 2, da Thais); os clientes 4 (Edir) e
    # 8 (terceiro 501) não têm cadastro: "sem rota".
    def acrescentar(self, *partes):
        """Acrescenta linhas ao cache já montado: (sql, [linhas]) para cada parte."""
        cache = self.calc.cache
        cache._con.close()
        con = duckdb.connect(str(cache.arquivo))
        for sql, linhas in partes:
            con.executemany(sql, linhas)
        con.close()
        cache._abrir()

    def montar_rotas(self, **kw):
        """O Rubens vende mais 500 de mussarela no dia 02/09 ao cliente 10, da ROTA 3: a comissão do dia para a mussarela
        (15 sobre 1.500) se reparte em 10 para o cliente 1 (ROTA 1) e 5 para o 10."""
        extras = [(D(2026, 9, 2), ES, 10, "CLIENTE", 32, 500.0, 25.0), *kw.pop("vendas_extras", ())]
        p = self.montar(vendas_extras=extras, **kw)
        self.acrescentar(
            ("INSERT INTO comissoes_vendas VALUES (?, ?, ?, ?, ?, ?)", [(D(2026, 9, 2), ES, "CLIENTE", 32, 500.0, 5.0)]),
            ("INSERT INTO clientes_detalhes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
             [(10, "SOL HOTELARIA", "VITORIA", "ES", 3, "ROTA 3 / ORLA", 4, "HOTEL", 0, D(2023, 1, 1))]))
        return p

    def test_filtro_de_vendedor(self):
        p = self.montar()
        r = p.comissao("2026-09")
        self.assertEqual([(v["id"], v["nome"], v["estado"], v["terceirizado"]) for v in r["filtros"]["vendedores"]],
                         [(ES, "Rubens", "ES", False), (BA, "Thais", "BA", False)])
        self.assertEqual((r["filtros"]["vendedor"], r["filtros"]["rota"], r["filtros"]["rotulo"]), (None, None, ""))
        # só a linha dele, igual à da tabela inteira; o código vem da página como texto
        f = p.comissao("2026-09", vendedor=str(BA))
        self.assertEqual([v["id"] for v in f["vendedores"]], [BA])
        self.assertEqual((f["total"]["a_pagar"], f["por_estado"]), (71.25, [{"estado": "BA", "vendedores": 1, "a_pagar": 71.25}]))
        self.assertEqual(f["vendedores"][0]["a_pagar"], next(v for v in r["vendedores"] if v["id"] == BA)["a_pagar"])
        self.assertEqual((f["filtros"]["vendedor"], f["filtros"]["rotulo"]), ([BA], "Thais"))
        self.assertEqual(len(f["filtros"]["vendedores"]), 2)  # a lista continua com todos
        # pelo calcular (a rota da API), também
        self.assertEqual([v["id"] for v in p.calcular("comissao", "2026-09", vendedor=ES)["vendedores"]], [ES])
        with self.assertRaises(ValueError):
            p.comissao("2026-09", vendedor="abc")
        with self.assertRaises(ValueError):  # fora do acesso
            p.comissao("2026-09", {BA}, vendedor=ES)
        with self.assertRaises(ValueError):  # o Edir não é das equipes BA e ES nem dos terceirizados aqui
            p.comissao("2026-09", vendedor=EDIR)

    def test_filtro_de_vendedor_sem_movimento(self):
        # a Samira (ES) não vendeu em setembro: a escolha vale, a lista a mostra e a tabela fica vazia
        p = self.montar(vendedores_extras=[(SAMIRA, "SAMIRA - ES", 3, "VALDIRENE", 0)])
        r = p.comissao("2026-09", vendedor=SAMIRA)
        self.assertEqual((r["vendedores"], r["total"]["a_pagar"]), ([], 0))
        self.assertIn(SAMIRA, [v["id"] for v in r["filtros"]["vendedores"]])

    def test_filtro_de_rota(self):
        p = self.montar_rotas()
        r = p.comissao("2026-09")
        es = next(v for v in r["vendedores"] if v["id"] == ES)
        self.assertEqual((es["vendido"], es["comissao_vendas"]), (2000, 19))  # 1.500 + 500; 15 + 0 + 4
        self.assertEqual([(x["id"], x["nome"], x["vendedores"]) for x in r["filtros"]["rotas"]],
                         [(1, "ROTA 1", [ES]), (2, "ROTA 2", [BA]), (3, "ROTA 3 / ORLA", [ES])])
        um = p.comissao("2026-09", rota="1")
        self.assertEqual([v["id"] for v in um["vendedores"]], [ES])
        es1 = um["vendedores"][0]
        # a mussarela do dia 02/09: 15 × 1.000 ÷ 1.500 = 10; a devolução e o brinde vencido são do cliente 1
        self.assertEqual((es1["vendido"], es1["comissao_vendas"], es1["devolvido"], es1["desc_devolucoes"],
                          es1["brindes"], es1["desc_brindes"], es1["a_pagar"]), (1500, 14, 150, 3.5, 30, 0.9, 9.6))
        self.assertEqual(next(x for x in es1["produtos"] if x["id"] == 32)["comissao"], 10)
        tres = p.comissao("2026-09", rota=3)
        self.assertEqual([(v["id"], v["vendido"], v["comissao_vendas"], v["a_pagar"]) for v in tres["vendedores"]],
                         [(ES, 500, 5, 5)])
        self.assertEqual(tres["filtros"]["rotulo"], "Rota ROTA 3 / ORLA")
        # a soma das rotas fecha com a tabela inteira
        self.assertEqual(es1["comissao_vendas"] + tres["vendedores"][0]["comissao_vendas"], es["comissao_vendas"])
        dois = p.comissao("2026-09", rota=2)
        self.assertEqual([(v["id"], v["a_pagar"]) for v in dois["vendedores"]], [(BA, 71.25)])
        # vendedor e rota juntos; sem rota no cadastro; rota que não existe
        junto = p.comissao("2026-09", vendedor=BA, rota=1)
        self.assertEqual((junto["vendedores"], junto["filtros"]["rotulo"]), ([], "Thais · Rota ROTA 1"))
        sem = p.comissao("2026-09", rota="sem")
        self.assertEqual((sem["vendedores"], sem["filtros"]["rotulo"]), ([], "Sem rota no cadastro"))
        self.assertIn("sem", [x["id"] for x in sem["filtros"]["rotas"]])  # a escolhida aparece na lista
        for rota in (99, "x"):
            with self.assertRaises(ValueError):
                p.comissao("2026-09", rota=rota)

    def test_rota_sem_a_comissao_de_promotor(self):
        p = self.montar(self.ligar((89, ES)), promotores=True)
        es = next(v for v in p.comissao("2026-09")["vendedores"] if v["id"] == ES)
        self.assertEqual((es["comissao_promotor"], es["a_pagar"]), (18, 24.6))
        r = p.comissao("2026-09", rota=1)
        es = r["vendedores"][0]
        self.assertEqual((es["comissao_promotor"], es["promotores"], es["devolvido"], es["a_pagar"]), (0, [], 150, 9.6))
        self.assertTrue(any(a.startswith("Com rota no filtro, a comissão como promotor fica fora (R$ 18,00 em "
                                         "setembro de 2026)") for a in r["avisos"]))
        self.assertTrue(any("de Rubens)" in a for a in p.comissao("2026-09", vendedor=ES, rota=1)["avisos"]))
        # a Thais não tem promotor ligado: nada a avisar
        self.assertFalse(any("como promotor fica fora" in a for a in p.comissao("2026-09", vendedor=BA, rota=2)["avisos"]))

    def test_filtros_dos_terceirizados(self):
        p = self.montar_terc()
        r = p.comissao("2026-09")
        terc = [(v["id"], v["terceirizado"]) for v in r["filtros"]["vendedores"] if v["terceirizado"]]
        self.assertEqual(terc, [(EDIR, True), (501, True)])
        self.assertEqual([(x["id"], x["vendedores"]) for x in r["filtros"]["rotas"]],
                         [(1, [ES]), (2, [BA]), ("sem", [EDIR, 501])])
        # um terceirizado escolhido: só o resumo dele
        e = p.comissao("2026-09", vendedor=EDIR)
        self.assertEqual((e["vendedores"], e["filtros"]["terceirizado"]), ([], True))
        m = e["terceirizados"]["produtos"][0]
        self.assertEqual((m["quantidade"], m["vendido"], m["devolvida"], m["comissao"]), (35, 700, 5, 70))
        self.assertEqual(e["terceirizados"]["vendedores"], [{"id": EDIR, "nome": "Edir", "vendeu": True}])
        # um vendedor das equipes: sem o resumo; os avisos da lista dos terceirizados só sem filtro
        self.assertIsNone(p.comissao("2026-09", vendedor=ES)["terceirizados"])
        # pela rota: os clientes deles não têm cadastro, então tudo cai em "sem rota"; na ROTA 1, nada
        self.assertEqual(p.comissao("2026-09", rota="sem")["terceirizados"]["total"], r["terceirizados"]["total"])
        self.assertEqual(p.comissao("2026-09", rota=1)["terceirizados"]["produtos"], [])
        with self.assertRaises(ValueError):  # quem não vê os terceirizados não pode escolher um deles
            p.comissao("2026-09", {BA}, vendedor=EDIR)

    def test_varios_vendedores(self):
        p = self.montar_terc()
        r = p.comissao("2026-09")
        linhas = {v["id"]: v for v in r["vendedores"]}
        # vários: as linhas deles, iguais às da tabela inteira; o texto da página ("124,141") ou uma lista
        for filtro in (f"{ES},{BA}", [BA, ES], f" {BA} , {ES},{ES}"):
            f = p.comissao("2026-09", vendedor=filtro)
            self.assertEqual(f["vendedores"], [linhas[ES], linhas[BA]])
            self.assertEqual(f["total"], r["total"])
            self.assertEqual((f["filtros"]["vendedor"], f["filtros"]["rotulo"]), (sorted([ES, BA]), "Rubens e Thais"))
            self.assertIsNone(f["terceirizados"])  # sem terceirizado escolhido, sem o resumo
        # um das equipes e um terceirizado: a linha dele e o resumo só do terceirizado
        m = p.comissao("2026-09", vendedor=[ES, EDIR])
        self.assertEqual(([v["id"] for v in m["vendedores"]], m["filtros"]["terceirizado"]), ([ES], False))
        self.assertEqual([v["id"] for v in m["terceirizados"]["vendedores"]], [EDIR])
        self.assertEqual(m["terceirizados"]["total"]["comissao"], 70)
        # só terceirizados: só o resumo, somando os escolhidos (os dois = o resumo inteiro)
        t = p.comissao("2026-09", vendedor=[EDIR, 501])
        self.assertEqual((t["vendedores"], t["filtros"]["terceirizado"]), ([], True))
        self.assertEqual(t["terceirizados"]["total"], r["terceirizados"]["total"])
        # três ou mais: o título diz quantos; os nomes vão em "escolhidos"
        tres = p.comissao("2026-09", vendedor=[ES, BA, EDIR])
        self.assertEqual(tres["filtros"]["rotulo"], "3 vendedores")
        self.assertEqual(tres["filtros"]["escolhidos"]["vendedores"], ["Rubens", "Thais", "Edir"])
        for errado in (f"{ES},abc", [ES, 99999]):  # um código inválido ou fora do acesso derruba o filtro inteiro
            with self.subTest(errado=errado), self.assertRaises(ValueError):
                p.comissao("2026-09", vendedor=errado)

    def test_varias_rotas(self):
        p = self.montar_rotas(terceirizados=[EDIR, 501], vendas_extras=self.VENDAS_TERC)
        r = p.comissao("2026-09")
        uma = {rota: p.comissao("2026-09", rota=rota) for rota in (1, 2, 3, "sem")}
        # duas rotas = a soma das duas (cada cliente está numa rota só)
        duas = p.comissao("2026-09", rota="3,1")
        # no título, uma rota pelo nome; duas ou mais, quantas (os nomes são longos)
        self.assertEqual((duas["filtros"]["rota"], duas["filtros"]["rotulo"]), ([1, 3], "2 rotas"))
        self.assertEqual(duas["filtros"]["escolhidos"]["rotas"], ["ROTA 1", "ROTA 3 / ORLA"])
        es = duas["vendedores"][0]
        for k in ("vendido", "comissao_vendas", "devolvido", "desc_devolucoes", "brindes", "desc_brindes", "a_pagar"):
            self.assertAlmostEqual(es[k], uma[1]["vendedores"][0][k] + uma[3]["vendedores"][0][k], msg=k)
        # todas as rotas = a tabela inteira (a comissão como promotor fica fora; aqui não há)
        todas = p.comissao("2026-09", rota=["sem", 2, 1, 3])
        self.assertEqual(todas["filtros"]["rotulo"], "4 rotas")
        self.assertEqual(todas["filtros"]["escolhidos"]["rotas"], ["ROTA 1", "ROTA 2", "ROTA 3 / ORLA", "Sem rota no cadastro"])
        self.assertEqual([(v["id"], v["a_pagar"]) for v in todas["vendedores"]],
                         [(v["id"], v["a_pagar"]) for v in r["vendedores"]])
        self.assertEqual(todas["terceirizados"]["total"], r["terceirizados"]["total"])
        self.assertEqual(uma["sem"]["terceirizados"]["total"], r["terceirizados"]["total"])  # os clientes deles: sem rota
        # vários vendedores e várias rotas juntos
        junto = p.comissao("2026-09", vendedor=[ES, BA], rota=[2, 3])
        self.assertEqual([(v["id"], v["a_pagar"]) for v in junto["vendedores"]],
                         [(ES, uma[3]["vendedores"][0]["a_pagar"]), (BA, uma[2]["vendedores"][0]["a_pagar"])])
        self.assertEqual(junto["filtros"]["rotulo"], "Rubens e Thais · 2 rotas")
        for errado in ("1,x", [1, 99]):
            with self.subTest(errado=errado), self.assertRaises(ValueError):
                p.comissao("2026-09", rota=errado)

    @unittest.skipUnless(TEM_FPDF and TEM_PYPDF and TEM_XLSX, "precisa do fpdf2, do pypdf e do XlsxWriter")
    def test_pdf_e_excel_com_varios(self):
        p = self.montar_rotas(terceirizados=[EDIR, 501], vendas_extras=self.VENDAS_TERC)
        conteudo, nome = p.pdf("comissao", "2026-09", vendedor=[ES, BA, EDIR], rota="1,2,3")
        self.assertEqual(nome, "Comissão dos vendedores - Setembro de 2026 - 3 vendedores - 3 rotas.pdf")
        texto = texto_pdf(conteudo)
        for trecho in ("Comissão dos vendedores · Setembro de 2026 · 3 vendedores · 3 rotas",
                       "Vendedores: Rubens, Thais e Edir.", "Rotas: ROTA 1, ROTA 2 e ROTA 3 / ORLA.",
                       "Só os clientes das rotas escolhidas"):
            self.assertIn(trecho, texto)
        folhas = planilhas_excel(p.excel("comissao", "2026-09", vendedor=[ES, BA], rota=[1, 2])[0])
        self.assertEqual(folhas["Comissão"][0][0], "Comissão dos vendedores · Setembro de 2026 · Rubens e Thais · 2 rotas")
        info = [ln[0] for ln in folhas["Comissão"][:8] if ln and ln[0]]
        self.assertIn("Rotas: ROTA 1 e ROTA 2.", info)
        self.assertTrue(any(x.startswith("Só os clientes das rotas escolhidas") for x in info))

    @unittest.skipUnless(TEM_FPDF and TEM_PYPDF, "precisa do fpdf2 e do pypdf")
    def test_pdf_com_filtro(self):
        p = self.montar_rotas()
        conteudo, nome = p.pdf("comissao", "2026-09", vendedor=ES, rota=3)
        self.assertEqual(nome, "Comissão dos vendedores - Setembro de 2026 - Rubens - Rota ROTA 3 - ORLA.pdf")
        texto = texto_pdf(conteudo)
        for trecho in ("Comissão dos vendedores · Setembro de 2026 · Rubens · Rota ROTA 3 / ORLA", "R$ 5,00",
                       "Só os clientes da rota"):
            self.assertIn(trecho, texto)
        self.assertNotIn("Thais", texto)
        self.assertIn("Nada de comissão com o filtro escolhido (Thais · Rota ROTA 3 / ORLA)",
                      texto_pdf(p.pdf("comissao", "2026-09", vendedor=BA, rota=3)[0]))
        # as outras abas não levam o filtro
        self.assertEqual(premiacoes_pdf.nome_arquivo({"aba": "vendedores", "mes": {"rotulo": "setembro de 2026"},
                                                      "filtros": {"rotulo": "Rubens"}}),
                         "Premiação dos vendedores - Setembro de 2026.pdf")

    @unittest.skipUnless(TEM_XLSX, "precisa do XlsxWriter")
    def test_excel_com_filtro(self):
        p = self.montar_terc()
        conteudo, nome = p.excel("comissao", "2026-09", vendedor=BA)
        self.assertEqual(nome, "Comissão dos vendedores - Setembro de 2026 - Thais.xlsx")
        folhas = planilhas_excel(conteudo)
        self.assertEqual(list(folhas), ["Comissão", "Por produto"])  # sem o resumo dos terceirizados
        self.assertEqual(folhas["Comissão"][0][0], "Comissão dos vendedores · Setembro de 2026 · Thais")
        self.assertEqual([ln[0] for ln in folhas["Comissão"] if ln and ln[0] in ("Rubens", "Thais")], ["Thais"])
        # um terceirizado escolhido: só a planilha dos terceirizados
        folhas = planilhas_excel(p.excel("comissao", "2026-09", vendedor=EDIR)[0])
        self.assertEqual(list(folhas), ["Terceirizados e PJ"])
        self.assertEqual(folhas["Terceirizados e PJ"][0][0], "Comissão dos terceirizados e PJ · Setembro de 2026 · Edir")

    # --- quadros da aba Comissão por pessoa (Premiações › Configurar › Acesso por usuário) ----------------------------
    def test_quadros_do_acesso(self):
        p = self.montar_terc()
        self.assertEqual(p.quadros_do_acesso(None, None), ["vendedores", "produtos", "terceirizados"])
        # o por produto só junto da tabela dos vendedores; os terceirizados, só para quem vê todos os vendedores
        self.assertEqual(p.quadros_do_acesso(None, None, ["produtos", "terceirizados"]), ["terceirizados"])
        self.assertEqual(p.quadros_do_acesso(None, {"BA"}, ["vendedores", "terceirizados"]), ["vendedores"])
        self.assertEqual(p.quadros_do_acesso({BA}, None, ["terceirizados"]), [])
        # sem nenhum quadro que a pessoa possa ver, a aba Comissão some (as outras ficam)
        self.assertEqual(p.abas_do_acesso({BA}, None, quadros=["terceirizados"]), ["vendedores"])
        with self.assertRaises(PermissionError) as e:
            p.calcular("comissao", "2026-09", {BA}, None, ["vendedores", "comissao"], [], quadros=["terceirizados"])
        self.assertIn("Terceirizados e PJ", str(e.exception))
        with self.assertRaises(PermissionError):
            p.calcular("comissao", "2026-09", None, None, ["comissao"], [], quadros=["produtos"])

    def test_so_a_tabela_dos_vendedores(self):
        p = self.montar_terc(cfg=self.ligar((89, ES), (70, BA)), promotores=True)
        todos = p.calcular("comissao", "2026-09")
        r = p.calcular("comissao", "2026-09", quadros=["vendedores"])
        self.assertEqual((r["quadros"], r["terceirizados"]), (["vendedores"], None))
        # as mesmas linhas e totais, sem o detalhe por produto e como promotor
        self.assertEqual([v["id"] for v in r["vendedores"]], [v["id"] for v in todos["vendedores"]])
        self.assertEqual(r["total"], todos["total"])
        self.assertTrue(all(v["produtos"] == [] and v["promotores"] == [] for v in r["vendedores"]))
        self.assertTrue(any(v["produtos"] for v in todos["vendedores"]))
        self.assertTrue(any(v["promotores"] for v in todos["vendedores"]))
        self.assertEqual([v["id"] for v in r["filtros"]["vendedores"]], [ES, BA])  # sem os terceirizados no filtro
        self.assertFalse(any("Terceirizados e PJ" in a or "Veja em Comissão por produto" in a for a in r["avisos"]))
        with self.assertRaises(ValueError):  # nem escolhendo um deles no filtro
            p.comissao("2026-09", vendedor=EDIR, quadros=["vendedores"])
        # com o detalhe por produto, igual a todos menos os terceirizados
        r = p.calcular("comissao", "2026-09", quadros=["vendedores", "produtos"])
        self.assertEqual((r["vendedores"], r["terceirizados"]), (todos["vendedores"], None))

    def test_so_os_terceirizados(self):
        p = self.montar_terc()
        todos = p.calcular("comissao", "2026-09")
        r = p.calcular("comissao", "2026-09", quadros=["terceirizados"])
        self.assertEqual((r["quadros"], r["vendedores"], r["por_estado"]), (["terceirizados"], [], []))
        self.assertEqual((r["total"]["a_pagar"], r["total"]["vendedores"]), (0, 0))
        self.assertEqual(r["terceirizados"], todos["terceirizados"])
        self.assertEqual([(v["id"], v["terceirizado"]) for v in r["filtros"]["vendedores"]], [(EDIR, True), (501, True)])
        self.assertEqual([x["id"] for x in r["filtros"]["rotas"]], ["sem"])  # só as rotas com venda deles
        with self.assertRaises(ValueError):  # um vendedor das equipes não está mais no filtro
            p.comissao("2026-09", vendedor=ES, quadros=["terceirizados"])

    @unittest.skipUnless(TEM_FPDF and TEM_PYPDF and TEM_XLSX, "precisa do fpdf2, do pypdf e do XlsxWriter")
    def test_pdf_e_excel_pelos_quadros(self):
        p = self.montar_terc()
        conteudo, nome = p.pdf("comissao", "2026-09", quadros=["terceirizados"])
        self.assertEqual(nome, "Comissão dos terceirizados e PJ - Setembro de 2026.pdf")
        texto = texto_pdf(conteudo)
        self.assertIn("Comissão dos terceirizados e PJ · Setembro de 2026", texto)
        self.assertIn("QUEIJO MUSSARELA 4KG", texto)
        self.assertNotIn("Rubens", texto)
        conteudo, nome = p.excel("comissao", "2026-09", quadros=["terceirizados"])
        self.assertEqual((list(planilhas_excel(conteudo)), nome),
                         (["Terceirizados e PJ"], "Comissão dos terceirizados e PJ - Setembro de 2026.xlsx"))
        self.assertEqual(list(planilhas_excel(p.excel("comissao", "2026-09", quadros=["vendedores"])[0])), ["Comissão"])
        texto = texto_pdf(p.pdf("comissao", "2026-09", quadros=["vendedores"])[0])
        self.assertIn("Rubens", texto)
        self.assertNotIn("QUEIJO MUSSARELA 4KG", texto)
        self.assertEqual(list(planilhas_excel(p.excel("comissao", "2026-09", quadros=["vendedores", "produtos"])[0])),
                         ["Comissão", "Por produto"])


class TestConfigNoBanco(BaseBanco):
    def test_grava_versoes(self):
        cfg = ConfigPremiacoes(self.banco)
        self.assertEqual(cfg.atual(), _valida(padrao()))
        uid = self.criar_usuario("admin2", "admin")
        novo = padrao()
        novo["supervisores"]["metas_mes"] = {"2026-10": {"ronaldo": {"cli": 990, "novos": 35}}}
        cfg.salvar(novo, {"id": uid, "nome": "Admin2"})
        self.assertEqual(ConfigPremiacoes(self.banco).atual()["supervisores"]["metas_mes"],
                         {"2026-10": {"ronaldo": {"cli": 990, "novos": 35}}})
        with self.banco.conexao() as con:
            self.assertEqual(con.execute("SELECT nome, salva_por_nome, dados->>'versao' FROM regras").fetchall(),
                             [("premiacoes", "Admin2", "2")])
        ruim = padrao()
        ruim["supervisores"]["lista"][1]["pesos"]["faturamento"] = 0.5
        with self.assertRaises(ValueError):
            cfg.salvar(ruim)

    def test_versao_1_salva(self):
        antiga = copy.deepcopy(V1)
        del antiga["comissao"]  # e de antes da aba Comissão
        with self.banco.conexao() as con:
            con.execute("INSERT INTO regras (nome, dados) VALUES ('premiacoes', %s::jsonb)", [json.dumps(antiga)])
        cfg = ConfigPremiacoes(self.banco)
        atual = cfg.atual()
        self.assertEqual((atual["versao"], atual["comissao"], atual["supervisores"]["lista"][0]["nome"]),
                         (2, {"motivos_brindes": [10, 11, 12, 16], "promotores": LIGACAO_PADRAO, "terceirizados": TERC_PADRAO},
                          "Marcos Vinicius"))
        self.assertEqual(atual["supervisores"]["metas_mes"]["2026-09"]["valdirene"], {"cli": 990})
        cfg.salvar(atual)  # salvar grava no formato novo
        with self.banco.conexao() as con:
            versoes = [r[0] for r in con.execute("SELECT dados->>'versao' FROM regras ORDER BY id").fetchall()]
        self.assertEqual(versoes, ["1", "2"])


if __name__ == "__main__":
    unittest.main()
