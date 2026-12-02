"""Página Inadimplência (bi/inadimplencia.py), com o cache sintético de tests/apoio.py: a cópia do banco é de 01/10/2026,
então inadimplente é a parcela em aberto com vencimento antes de 24/09 (mais de 7 dias).

Os títulos de lá, parcela a parcela (PARCELAS_UMA_A_UMA): o mercado (cliente 1, carteira do ES) deve a 2ª parcela do 103
(R$ 650, 8 dias), tem o 104 vencido há 7 dias (ainda na tolerância; o título é de um vendedor da BA) e o 105 a vencer com
R$ 100 pagos em parte; a padaria (2, carteira da BA) deve o 201 (R$ 2.500, 28 dias), passa do limite e está bloqueada."""
from __future__ import annotations

import http.client
import json
import logging
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import app
from bi.inadimplencia import (Inadimplencia, concentracao, faixa_de, fins_de_mes, nome_faixa, nome_prazo,
                              situacao_aberta)
from tests.apoio import BA, D, EDIR, ES, NOMES, PARCELAS_UMA_A_UMA, criar_calc
from tests.test_arquivos import TEM_PDF, TEM_XLSX, ler_excel


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        self.calc = None

    def tearDown(self):
        if self.calc is not None and self.calc.cache._con is not None:
            self.calc.cache._con.close()
        self._tmp.cleanup()

    def pagina(self, **cache) -> Inadimplencia:
        self.calc = criar_calc(self.pasta, **cache)
        return Inadimplencia(self.calc, lambda: dict(NOMES))


class TestFuncoes(unittest.TestCase):
    def test_faixas_e_situacao(self):
        self.assertEqual([faixa_de(d) for d in (-3, 0, 7, 8, 15, 16, 30, 31, 90, 91, 180, 181, 4000)],
                         [None, None, None, "8-15", "8-15", "16-30", "16-30", "31-60", "61-90", "91-180", "91-180",
                          "181+", "181+"])
        self.assertEqual((nome_faixa((8, 15)), nome_faixa((181, None))), ("8 a 15 dias", "Mais de 180 dias"))
        self.assertEqual([situacao_aberta(d) for d in (-1, 0, 1, 7, 8)],
                         ["a_vencer", "a_vencer", "vencido", "vencido", "inadimplente"])

    def test_fins_de_mes(self):
        self.assertEqual(fins_de_mes(D(2026, 3, 15), 3), [D(2025, 12, 31), D(2026, 1, 31), D(2026, 2, 28)])
        self.assertEqual(fins_de_mes(D(2026, 3, 15), 0), [])

    def test_prazo_e_concentracao(self):
        self.assertEqual([nome_prazo(p) for p in ("14  E 21 DIAS", "A VISTA", None, "")],
                         ["14 e 21 dias", "À vista", "Sem prazo no título", "Sem prazo no título"])
        c = concentracao([10.0] * 30 + [0.0, -5.0])
        self.assertEqual((c["total"], c["clientes"]), (300.0, 30))
        self.assertAlmostEqual(c["top10"], 1 / 3)
        self.assertAlmostEqual(c["top20"], 2 / 3)
        self.assertEqual(concentracao([])["top10"], None)


class TestVisaoGeral(Base):
    def test_cartoes_composicao_e_faixas(self):
        d = self.pagina().calcular()
        self.assertEqual((d["aba"], d["modo"], d["hoje"], d["tolerancia"], d["avisos"]),
                         ("geral", "parcelas", "2026-10-01", 7, []))
        hoje = d["cartoes"]["hoje"]
        # 650 da 2ª parcela do 103 + 2.500 do 201; em aberto: mais os 200 do 104 e os 300 que faltam do 105
        self.assertEqual((hoje["inadimplente"], hoje["parcelas"], hoje["clientes"], hoje["em_aberto"]),
                         (3150.0, 2, 2, 3650.0))
        self.assertEqual(hoje["vendas_12m"], 6600.0)  # os títulos emitidos em 365 dias (o 106 é de antes; o de 7190 não)
        self.assertAlmostEqual(hoje["pct_vendas"], 3150 / 6600, places=4)
        self.assertAlmostEqual(hoje["pct_aberto"], 3150 / 3650, places=4)
        self.assertEqual([(x["id"], x["valor"], x["parcelas"], x["clientes"]) for x in d["composicao"]],
                         [("a_vencer", 300.0, 1, 1), ("vencido", 200.0, 1, 1), ("inadimplente", 3150.0, 2, 2)])
        faixas = {x["id"]: (x["valor"], x["parcelas"], x["clientes"]) for x in d["faixas"]}
        self.assertEqual((faixas["8-15"], faixas["16-30"], faixas["31-60"]), ((650.0, 1, 1), (2500.0, 1, 1), (0.0, 0, 0)))
        self.assertEqual(sum(v for v, _, _ in faixas.values()), hoje["inadimplente"])
        self.assertEqual(d["muito_antigo"]["valor"], 0.0)

    def test_historico_refeito_pelas_datas(self):
        d = self.pagina().calcular()
        evolucao = {x["mes"]["valor"]: x for x in d["evolucao"]}
        self.assertEqual(len(evolucao), 24)
        self.assertEqual(list(evolucao)[-1], "2026-09")
        # 31/08: as duas parcelas do 102 ainda não tinham sido pagas e nenhuma estava vencida há mais de 7 dias
        self.assertEqual((evolucao["2026-08"]["inadimplente"], evolucao["2026-08"]["em_aberto"]), (0.0, 500.0))
        # 30/09: o 201 (vencido em 03/09) já era inadimplente; a 2ª parcela do 103 tinha 7 dias (tolerância); o 401
        # foi pago no próprio dia 30
        set_ = evolucao["2026-09"]
        self.assertEqual((set_["inadimplente"], set_["parcelas"], set_["clientes"], set_["em_aberto"]),
                         (2500.0, 1, 1, 3650.0))
        self.assertEqual(d["cartoes"]["anterior"]["dia"], "2026-09-30")
        self.assertEqual(d["cartoes"]["anterior"]["inadimplente"], 2500.0)
        self.assertEqual(evolucao["2025-10"]["inadimplente"], 0.0)  # o 106 foi pago 7 dias depois: nunca passou disso
        self.assertEqual(d["cartoes"]["media"]["meses"], 12)
        self.assertAlmostEqual(d["cartoes"]["media"]["inadimplente"], 2500 / 12, places=3)

    def test_entrou_e_foi_regularizado(self):
        d = self.pagina().calcular()
        entradas = {x["mes"]["valor"]: x for x in d["entradas"]}
        self.assertEqual(len(entradas), 13)
        # setembro: a 2ª parcela do 102 completou 8 dias em 15/09 e foi paga nesse dia; o 201 completou em 11/09 e segue
        s = entradas["2026-09"]
        self.assertEqual((s["entrou"], s["parcelas"], s["clientes"], s["regularizado"], s["segue"], s["parcial"]),
                         (2750.0, 2, 2, 250.0, 2500.0, False))
        # outubro (mês em andamento): a 2ª parcela do 103 completou 8 dias em 01/10
        o = entradas["2026-10"]
        self.assertEqual((o["entrou"], o["regularizado"], o["segue"], o["parcial"]), (650.0, 0.0, 650.0, True))
        self.assertEqual(entradas["2026-08"]["entrou"], 0.0)

    def test_parcela_atrasada_dentro_de_titulo_a_vencer(self):
        # título de R$ 3.000 em 3 parcelas (15, 22 e 29/09), só a 1ª paga: pelo título (vencimento da última) são 2 dias
        # de atraso; pela parcela, a 2ª já deve há 9 dias
        titulo = (501, 7, BA, D(2026, 9, 1), D(2026, 9, 29), None, 0, 3000.0)
        parcelas = [(5011, 501, 1, D(2026, 9, 15), D(2026, 9, 15), D(2026, 9, 16), 1, 0, 1000.0, 1000.0, 0.0, 0.0),
                    (5012, 501, 2, D(2026, 9, 22), D(2026, 9, 22), None, 0, 0, 1000.0, 0.0, 0.0, 0.0),
                    (5013, 501, 3, D(2026, 9, 29), D(2026, 9, 29), None, 0, 0, 1000.0, 0.0, 0.0, 0.0)]
        extras = {"titulos_extras": [titulo], "parcelas_extras": [(501, 3, 1, 1000.0)]}
        d = self.pagina(linhas_parcelas=[*PARCELAS_UMA_A_UMA, *parcelas], **extras).calcular()
        self.assertEqual((d["cartoes"]["hoje"]["inadimplente"], d["cartoes"]["hoje"]["parcelas"]), (4150.0, 3))
        self.calc.cache._con.close()
        (self.pasta / "cache.duckdb").unlink()
        d = self.pagina(parcelas_detalhe=False, **extras).calcular()
        self.assertEqual((d["modo"], d["cartoes"]["hoje"]["inadimplente"], d["cartoes"]["hoje"]["em_aberto"]),
                         ("titulos", 3150.0, 5650.0))


class TestRecortes(Base):
    def test_regiao_supervisor_e_vendedores(self):
        p = self.pagina()
        d = p.calcular()
        self.assertEqual([r["id"] for r in d["regioes"]], ["BA", "ES", "TERC"])
        self.assertEqual({s["id"]: s["nome"] for s in d["supervisores"]}, {7: "Marcos", 8: "Terc", 3: "Valdirene"})
        # o Edir é da região BA; só aparece quem tem título em aberto ou emitido em 12 meses na carteira
        self.assertEqual([(v["id"], v["nome"], v["regiao"]) for v in d["vendedores_filtro"]],
                         [(EDIR, "Edir", "BA"), (BA, "Thais", "BA"), (ES, "Rubens", "ES")])
        valor = lambda **k: p.calcular(**k)["cartoes"]["hoje"]["inadimplente"]  # noqa: E731
        self.assertEqual((valor(regiao="BA"), valor(regiao="ES"), valor(regiao="TERC")), (2500.0, 650.0, 0.0))
        self.assertEqual((valor(supervisor="3"), valor(supervisor=7), valor(supervisor="8")), (650.0, 2500.0, 0.0))
        self.assertEqual((valor(vendedores=[ES]), valor(vendedores=[BA, EDIR])), (650.0, 2500.0))
        d = p.calcular(regiao="BA", supervisor="8")
        self.assertEqual(([v["id"] for v in d["vendedores_filtro"]], [s["id"] for s in d["supervisores"]]),
                         ([EDIR], [7, 8]))
        for ruim in ({"aba": "nada"}, {"regiao": "SP"}, {"supervisor": "x"}, {"supervisor": "99"},
                     {"regiao": "ES", "supervisor": "7"}):
            with self.assertRaises(ValueError, msg=ruim):
                p.calcular(**ruim)

    def test_o_usuario_so_ve_as_carteiras_do_acesso(self):
        p = self.pagina()
        d = p.calcular(permitidos={BA})
        self.assertEqual((d["cartoes"]["hoje"]["inadimplente"], [r["id"] for r in d["regioes"]],
                          [v["id"] for v in d["vendedores_filtro"]]), (2500.0, ["BA"], [BA]))
        d = p.calcular(equipes={"ES"})
        self.assertEqual((d["cartoes"]["hoje"]["inadimplente"], d["cartoes"]["hoje"]["vendas_12m"],
                          [s["id"] for s in d["supervisores"]]), (650.0, 3400.0, [3]))
        self.assertEqual(p.calcular(vendedores=[BA], equipes={"ES"})["cartoes"]["hoje"]["inadimplente"], 0.0)
        self.assertEqual([x["id"] for x in p.calcular("cobranca", equipes={"ES"})["itens"]], [1])
        with self.assertRaises(PermissionError):
            p.calcular(regiao="BA", equipes={"ES"})
        with self.assertRaises(ValueError):  # supervisor de fora do acesso: não diz se existe
            p.calcular(supervisor="7", equipes={"ES"})

    def test_conta_oculta_so_para_quem_ve_tudo(self):
        # o vendedor 139 é da equipe OCULTO no padrão das metas: entra no total (como Terceirizados) só sem limite
        p = self.pagina(vendedores_extras=[(139, "CONTA INTERNA", None, None, 0)],
                        clientes_extras=[(60, "CLIENTE DA CONTA INTERNA", 139, "SERRA", "ES", 0, D(2024, 1, 1))],
                        titulos_extras=[(601, 60, 139, D(2026, 8, 1), D(2026, 8, 15), None, 0, 90.0)])
        self.assertEqual(p.calcular()["cartoes"]["hoje"]["inadimplente"], 3240.0)
        self.assertEqual(p.calcular(regiao="TERC")["cartoes"]["hoje"]["inadimplente"], 90.0)
        self.assertEqual(p.calcular(permitidos={139, ES})["cartoes"]["hoje"]["inadimplente"], 650.0)
        self.assertEqual({s["nome"] for s in p.calcular()["supervisores"]}, {"Marcos", "Terc", "Valdirene", "Sem supervisor"})
        self.assertEqual(p.calcular(supervisor="0")["cartoes"]["hoje"]["inadimplente"], 90.0)


class TestCobranca(Base):
    def test_lista_por_cliente(self):
        d = self.pagina().calcular("cobranca")
        self.assertEqual([x["id"] for x in d["itens"]], [2, 1])  # o que deve mais vem primeiro
        self.assertEqual(d["total"], {"inadimplente": 3150.0, "clientes": 2, "parcelas": 2, "em_aberto": 3650.0})
        padaria, mercado = d["itens"]
        self.assertEqual((padaria["nome"], padaria["cidade"], padaria["uf"], padaria["vendedor"], padaria["supervisor"],
                          padaria["regiao"]),
                         ("PADARIA DA MARIA", "PORTO SEGURO", "BA", {"id": BA, "nome": "Thais"}, "Marcos", "BA"))
        self.assertEqual((padaria["inadimplente"], padaria["parcelas"], padaria["dias"], padaria["faixa"],
                          padaria["em_aberto"], padaria["limite"], padaria["pct_limite"]),
                         (2500.0, 1, 28, "16-30", 2500.0, 2000.0, 1.25))
        self.assertEqual((padaria["bloqueado"], padaria["bloqueado_em"], padaria["alertas"]),
                         (True, "2026-09-20", ["acima_limite"]))
        self.assertEqual((mercado["inadimplente"], mercado["parcelas"], mercado["dias"], mercado["em_aberto"],
                          mercado["limite"], mercado["bloqueado"], mercado["alertas"], mercado["vendido_por_outro"]),
                         (650.0, 1, 8, 1150.0, 5000.0, False, [], False))
        # a última compra é a mais recente entre a venda e o título; o último pagamento, o da 1ª parcela do 103
        self.assertEqual((mercado["ultima_compra"], mercado["ultima_quitacao"], mercado["atrasos_12m"],
                          mercado["meses_com_atraso"]), ("2026-09-28", "2026-09-16", 2, 2))
        abertas = [(a["nota"], a["numero"], a["de"], a["vencimento"], a["dias"], a["situacao"], a["valor"], a["saldo"])
                   for a in mercado["abertas"]]
        self.assertEqual(abertas, [
            ("000103", 2, 2, "2026-09-23", 8, "inadimplente", 650.0, 650.0),
            ("000104", 1, 1, "2026-09-24", 7, "vencido", 200.0, 200.0),
            ("000105", 1, 1, "2026-10-26", -25, "a_vencer", 400.0, 300.0)])  # pago em parte: falta R$ 300
        # o vencimento alterado só aparece quando mudou mais de 3 dias (o 105 era 19/10 e passou para 26/10)
        self.assertEqual([a["vencimento_anterior"] for a in mercado["abertas"]], [None, None, "2026-10-19"])
        self.assertEqual(mercado["abertas"][0]["prazo"], "28 dias")
        self.assertEqual(d["concentracao"]["top10"], 1.0)

    def test_alertas(self):
        # o açougue (3, limite de R$ 1.000, desbloqueado) deve um título de janeiro, atrasou em março e maio e recebeu
        # uma venda a prazo em setembro com a dívida em aberto
        extras = [(301, 3, ES, D(2026, 1, 1), D(2026, 1, 15), None, 0, 900.0),
                  (302, 3, ES, D(2026, 9, 20), D(2026, 10, 20), None, 0, 300.0),
                  (303, 3, ES, D(2026, 3, 1), D(2026, 3, 10), D(2026, 3, 30), 1, 100.0),
                  (304, 3, ES, D(2026, 5, 1), D(2026, 5, 10), D(2026, 6, 1), 1, 100.0)]
        d = self.pagina(titulos_extras=extras).calcular("cobranca")
        acougue = next(x for x in d["itens"] if x["id"] == 3)
        self.assertEqual((acougue["inadimplente"], acougue["dias"], acougue["faixa"], acougue["em_aberto"],
                          acougue["meses_com_atraso"], acougue["atrasos_12m"]), (900.0, 259, "181+", 1200.0, 3, 3))
        self.assertEqual(acougue["alertas"], ["vendeu", "sem_bloqueio", "acima_limite", "reincidente", "antigo"])
        self.assertEqual(acougue["vendeu"], {"titulos": 1, "valor": 300.0, "ultima": "2026-09-20"})
        resumo = {x["id"]: x for x in d["alertas"]}
        self.assertEqual({k: (x["clientes"], x["valor"]) for k, x in resumo.items()},
                         {"vendeu": (1, 900.0), "sem_bloqueio": (1, 900.0), "acima_limite": (2, 3400.0),
                          "reincidente": (1, 900.0), "antigo": (1, 900.0)})
        self.assertEqual(resumo["vendeu"]["vendas"], {"dias": 90, "clientes": 1, "titulos": 1, "valor": 300.0})
        self.assertIn("já tinha parcela vencida há mais de 7 dias", resumo["vendeu"]["descricao"])
        # a padaria tem 28 dias e está bloqueada: não entra no alerta de bloqueio
        self.assertNotIn("sem_bloqueio", next(x for x in d["itens"] if x["id"] == 2)["alertas"])

    def test_vendido_por_outro_vendedor_e_sem_bloqueio_no_cache(self):
        # o 104 (título de um vendedor da BA, cliente da carteira do ES) passa a ter 9 dias de atraso
        calc = criar_calc(self.pasta, bloqueios=False)
        calc.cache._con.close()
        import duckdb
        con = duckdb.connect(str(self.pasta / "cache.duckdb"))
        con.execute("UPDATE parcelas_receber SET vencimento = DATE '2026-09-22' WHERE id_titulo = 104")
        con.close()
        calc.cache._abrir()
        self.calc = calc
        d = Inadimplencia(calc, lambda: dict(NOMES)).calcular("cobranca")
        mercado = next(x for x in d["itens"] if x["id"] == 1)
        self.assertEqual((mercado["inadimplente"], mercado["vendido_por_outro"], mercado["vendedor"]["id"],
                          mercado["bloqueado"]), (850.0, True, ES, None))
        self.assertNotIn("sem_bloqueio", {x["id"] for x in d["alertas"]})
        self.assertTrue(any("bloqueio" in a for a in d["avisos"]))


class TestVendedores(Base):
    def test_por_vendedor_supervisor_cidade_e_prazo(self):
        d = self.pagina(prazos_titulos={201: "A VISTA", 103: "14 E 21 DIAS"}).calcular("vendedores")
        # os filtros da página seguem no lugar: as tabelas têm outro nome
        self.assertEqual((d["vendedores"], [s["id"] for s in d["supervisores"]]), ([], [7, 8, 3]))
        vend = {x["id"]: x for x in d["por_vendedor"]}
        self.assertEqual([x["id"] for x in d["por_vendedor"]], [BA, ES, EDIR])  # pelo valor inadimplente
        self.assertEqual((vend[ES]["nome"], vend[ES]["regiao"], vend[ES]["supervisor"]), ("Rubens", "ES", "Valdirene"))
        self.assertEqual((vend[ES]["inadimplente"], vend[ES]["parcelas"], vend[ES]["clientes"], vend[ES]["em_aberto"],
                          vend[ES]["vendas_12m"]), (650.0, 1, 1, 1150.0, 3400.0))
        self.assertAlmostEqual(vend[ES]["pct_vendas"], 650 / 3400, places=4)
        # venceu há mais de 7 dias nos 12 meses: 3.400 (o 104, com 7 dias, fica fora); pagos até 7 dias depois: 2.500
        self.assertAlmostEqual(vend[ES]["pontualidade"], 2500 / 3400, places=4)
        self.assertEqual((vend[BA]["inadimplente"], vend[BA]["vendas_12m"], vend[BA]["pontualidade"]), (2500.0, 2500.0, 0.0))
        self.assertEqual((vend[EDIR]["inadimplente"], vend[EDIR]["vendas_12m"], vend[EDIR]["pontualidade"]),
                         (0.0, 700.0, None))
        self.assertEqual({x["nome"]: x["inadimplente"] for x in d["por_supervisor"]},
                         {"Marcos": 2500.0, "Valdirene": 650.0, "Terc": 0.0})
        self.assertEqual({x["nome"]: x["inadimplente"] for x in d["por_cidade"]},
                         {"PORTO SEGURO/BA": 2500.0, "VILA VELHA/ES": 650.0, "Sem cidade no cadastro": 0.0})
        self.assertEqual({x["nome"]: x["inadimplente"] for x in d["por_area"]},
                         {"ROTA 2": 2500.0, "ROTA 1": 650.0, "Sem área no cadastro": 0.0})
        prazos = {x["nome"]: x for x in d["por_prazo"]}
        self.assertEqual([x["nome"] for x in d["por_prazo"]], ["À vista", "14 e 21 dias", "28 dias"])  # pelo último dia
        self.assertEqual((prazos["À vista"]["inadimplente"], prazos["14 e 21 dias"]["inadimplente"],
                          prazos["14 e 21 dias"]["dias"], prazos["14 e 21 dias"]["parcelado"],
                          prazos["28 dias"]["inadimplente"], prazos["28 dias"]["vendas_12m"]),
                         (2500.0, 650.0, 21, True, 0.0, 2800.0))
        total = d["total"]
        self.assertEqual((total["inadimplente"], total["clientes"], total["em_aberto"], total["vendas_12m"]),
                         (3150.0, 2, 3650.0, 6600.0))
        for corte in ("por_vendedor", "por_supervisor", "por_cidade", "por_area", "por_prazo"):
            self.assertEqual(sum(x["inadimplente"] for x in d[corte]), 3150.0, corte)


class TestPagamento(Base):
    def test_por_vencimento_quitacao_e_de_cada_100(self):
        d = self.pagina().calcular("pagamento")
        venc = {x["mes"]["valor"]: x for x in d["por_vencimento"]}
        # vencidas em setembro: a 2ª do 102 (paga 8 dias depois), a 1ª do 103 (no dia) e três em aberto
        s = venc["2026-09"]
        self.assertEqual((s["total"], s["ate_vencimento"], s["ate_7"], s["ate_30"], s["ate_60"], s["depois_60"],
                          s["em_aberto"], s["completo"]), (4250.0, 650.0, 0.0, 250.0, 0.0, 0.0, 3350.0, False))
        a = venc["2026-08"]  # o 101 e a 1ª do 102, pagos 1 dia depois
        self.assertEqual((a["total"], a["ate_7"], a["em_aberto"]), (1250.0, 1250.0, 0.0))
        self.assertEqual((venc["2026-07"]["completo"], venc["2026-10"]["parcial"], venc["2026-10"]["total"]),
                         (True, True, 0.0))  # o 401 e o 105 vencem depois de hoje
        por_100 = {x["dias"]: x for x in d["de_cada_100"]}
        self.assertEqual((por_100[0]["venceu"], por_100[0]["passou"]), (6100.0, 5450.0))
        # venceram há mais de 7 dias: 5.900 (o 104 fica fora); passaram de 7: a 2ª do 102, a 2ª do 103 e o 201
        self.assertEqual((por_100[7]["venceu"], por_100[7]["passou"]), (5900.0, 3400.0))
        self.assertAlmostEqual(por_100[7]["por_100"], 100 * 3400 / 5900, places=3)
        quit_ = {x["mes"]["valor"]: x for x in d["por_quitacao"]}
        s = quit_["2026-09"]
        self.assertEqual((s["recebido"], s["parcelas"], s["atrasadas"], s["atraso_medio"], s["valor_atrasado"],
                          s["juros"], s["com_juros"], s["abatimento"]), (1850.0, 4, 1, 8.0, 250.0, 5.0, 1, 0.0))
        self.assertAlmostEqual(s["prazo_combinado"], 42350 / 1850, places=3)
        self.assertAlmostEqual(s["prazo_real"], (22 * 250 + 36 * 250 + 14 * 650 + 25 * 700) / 1850, places=3)
        self.assertEqual(quit_["2026-01"]["recebido"], 0.0)  # o título com a emissão digitada errada (7190) fica fora

    def test_sem_as_parcelas_uma_a_uma_conta_por_titulo(self):
        p = self.pagina(parcelas_detalhe=False)
        d = p.calcular()
        self.assertEqual(d["modo"], "titulos")
        self.assertIn("ainda não chegaram", d["avisos"][0])
        hoje = d["cartoes"]["hoje"]  # o 103 pelo que falta (1.300 − 650) e pelo vencimento da última parcela
        self.assertEqual((hoje["inadimplente"], hoje["parcelas"], hoje["em_aberto"]), (3150.0, 2, 3650.0))
        pag = p.calcular("pagamento")
        self.assertEqual((pag["por_quitacao"][-2]["juros"], pag["por_quitacao"][-2]["abatimento"]), (None, None))
        self.assertIsNone(p.calcular("vendedores")["por_prazo"])
        cobranca = p.calcular("cobranca")
        mercado = next(x for x in cobranca["itens"] if x["id"] == 1)
        self.assertEqual([(a["nota"], a["numero"], a["de"], a["saldo"]) for a in mercado["abertas"]],
                         [(None, None, None, 650.0), (None, None, None, 200.0), (None, None, None, 300.0)])
        # os textos falam de título, não de parcela
        self.assertIn("já tinha título vencido há mais de 7 dias", cobranca["alertas"][0]["descricao"])
        self.calc.cache.info["parcelas_detalhe_erro"] = "Column unknown VENCIMENTOANTERIOR"
        self.assertIn("Não deu para ler", p.calcular()["avisos"][0])

    def test_sem_os_titulos_avisa(self):
        p = self.pagina(credito=False)
        with self.assertRaises(RuntimeError) as e:
            p.calcular()
        self.assertIn("ainda não chegaram", str(e.exception))


class TestArquivo(Base):
    USUARIO = {"login": "ana", "nome": "Ana"}

    @unittest.skipUnless(TEM_XLSX, "sem o pacote XlsxWriter")
    def test_excel_na_ordem_da_tela(self):
        p = self.pagina()
        conteudo, nome, formato = p.exportar(self.USUARIO, {"formato": "excel", "itens": [1, 2, 999],
                                                            "filtros": "Região: todas"})
        self.assertEqual((nome, formato), ("Inadimplência - Lista de cobrança - 2026-10-01.xlsx", "excel"))
        linhas = ler_excel(conteudo, {"cliente": "Cliente", "cod": "Código do cliente", "valor": "Inadimplente (R$)",
                                      "dias": "Dias da mais antiga", "pct": "% do limite em uso",
                                      "bloq": "Bloqueado no ERP", "alertas": "Alertas", "vendedor": "Vendedor"})
        self.assertEqual([(x["cliente"], int(x["cod"]), float(x["valor"]), int(x["dias"])) for x in linhas],
                         [("MERCADO DO JOAO", 1, 650.0, 8), ("PADARIA DA MARIA", 2, 2500.0, 28)])
        self.assertEqual((float(linhas[1]["pct"]), linhas[1]["bloq"], linhas[1]["alertas"], linhas[1]["vendedor"]),
                         (125.0, "Sim", "Acima do limite", "Thais"))
        # o acesso de quem baixa vale: quem só vê o ES não leva a padaria
        conteudo, _, _ = p.exportar(self.USUARIO, {"formato": "excel", "itens": [2, 1]}, equipes={"ES"})
        self.assertEqual([x["cliente"] for x in ler_excel(conteudo, {"cliente": "Cliente"})], ["MERCADO DO JOAO"])

    @unittest.skipUnless(TEM_PDF, "sem o pacote fpdf2")
    def test_pdf(self):
        conteudo, nome, formato = self.pagina().exportar(self.USUARIO, {"formato": "pdf", "itens": [2, 1]})
        self.assertTrue(conteudo.startswith(b"%PDF"))
        self.assertEqual((nome, formato), ("Inadimplência - Lista de cobrança - 2026-10-01.pdf", "pdf"))

    def test_pedidos_invalidos(self):
        p = self.pagina()
        for corpo in ({"formato": "csv", "itens": [1]}, {"formato": "excel", "itens": []}, {"formato": "excel"},
                      {"formato": "excel", "itens": ["x"]}, {"formato": "excel", "itens": [999]},
                      {"formato": "excel", "itens": [2], "regiao": "ES"}, None):
            with self.assertRaises(ValueError, msg=corpo):
                p.exportar(self.USUARIO, corpo)


class UsuariosFalsos:
    def __init__(self, pessoas):
        self.pessoas = pessoas

    def da_sessao(self, valor):
        return self.pessoas.get(valor)


class TestRota(Base):
    def setUp(self):
        super().setUp()
        nulo = logging.NullHandler()
        logging.getLogger("bi").addHandler(nulo)
        self.addCleanup(logging.getLogger("bi").removeHandler, nulo)
        pagina = self.pagina()
        pessoa = lambda id_, papel, paginas, escopo: {"id": id_, "login": f"p{id_}", "nome": f"P{id_}",  # noqa: E731
                                                     "papel": papel, "paginas": paginas, "visoes": ["es", "ba", "edir"],
                                                     "escopo": escopo}
        pessoas = {"chefe": pessoa(1, "admin", [], None),
                   "es": pessoa(2, "visualizador", ["inadimplencia"], {"modo": "equipes", "equipes": ["ES"]}),
                   "metas": pessoa(3, "visualizador", ["metas"], {"modo": "todos"})}
        self.app = SimpleNamespace(usuarios=UsuariosFalsos(pessoas), calc=self.calc, inadimplencia=pagina, vps=False)
        manipulador = type("ManipuladorDoTeste", (app.Manipulador,), {"app": self.app})
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), manipulador)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def pedir(self, caminho: str, quem: str, corpo: dict | None = None):
        con = http.client.HTTPConnection("127.0.0.1", self.servidor.server_address[1], timeout=30)
        try:
            cabecalhos = {"Cookie": f"{app.COOKIE}={quem}"}
            if corpo is None:
                con.request("GET", caminho, headers=cabecalhos)
            else:
                con.request("POST", caminho, body=json.dumps(corpo), headers={**cabecalhos,
                                                                              "Content-Type": "application/json"})
            r = con.getresponse()
            dados = r.read()
            return r.status, (json.loads(dados or b"null") if "json" in (r.getheader("Content-Type") or "") else dados)
        finally:
            con.close()

    def test_rota(self):
        status, d = self.pedir("/api/inadimplencia", "chefe")
        self.assertEqual((status, d["aba"], d["cartoes"]["hoje"]["inadimplente"]), (200, "geral", 3150.0))
        status, d = self.pedir("/api/inadimplencia?aba=cobranca&regiao=BA&vendedores=141", "chefe")
        self.assertEqual((status, [x["id"] for x in d["itens"]]), (200, [2]))
        status, d = self.pedir("/api/inadimplencia?aba=vendedores&supervisor=3", "es")  # só as carteiras do acesso
        self.assertEqual((status, d["total"]["inadimplente"], [r["id"] for r in d["regioes"]]), (200, 650.0, ["ES"]))
        self.assertEqual(self.pedir("/api/inadimplencia?regiao=BA", "es")[0], 403)  # região de fora do acesso
        self.assertEqual(self.pedir("/api/inadimplencia", "metas")[0], 403)  # sem a página
        self.assertEqual(self.pedir("/api/inadimplencia?aba=nada", "chefe")[0], 400)
        self.assertEqual(self.pedir("/api/inadimplencia", "ninguem")[0], 401)

    def test_rota_do_arquivo(self):
        self.assertEqual(self.pedir("/api/inadimplencia/exportar", "metas", {"formato": "excel", "itens": [1]})[0], 403)
        self.assertEqual(self.pedir("/api/inadimplencia/exportar", "ninguem", {"formato": "excel", "itens": [1]})[0], 401)
        self.assertEqual(self.pedir("/api/inadimplencia/exportar", "chefe", {"formato": "csv", "itens": [1]})[0], 400)
        if TEM_XLSX:
            status, conteudo = self.pedir("/api/inadimplencia/exportar", "es", {"formato": "excel", "itens": [2, 1]})
            self.assertEqual(status, 200)
            self.assertEqual([x["cliente"] for x in ler_excel(conteudo, {"cliente": "Cliente"})], ["MERCADO DO JOAO"])


if __name__ == "__main__":
    unittest.main()
