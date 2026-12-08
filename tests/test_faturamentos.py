"""O ritmo das Metas da Bahia pelos faturamentos das áreas (bi/faturamentos.py e bi/metas.py): as datas de faturamento
de uma área, o plano de um vendedor e a página Metas com o dia de faturamento configurado. Usa o cache sintético de
tests/apoio.py (setembro de 2026: sextas 4, 11, 18 e 25; terças 1, 8, 15, 22 e 29; o 7 de Setembro na segunda)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bi import faturamentos
from bi.calendario import Calendario
from tests.apoio import BA, D, criar_calc

SEXTA = {"dias": [5], "quinzenal": None}


class TestDatas(unittest.TestCase):
    def setUp(self):
        self.cal = Calendario()

    def datas(self, regra, ano, mes):
        inicio = D(ano, mes, 1)
        return [d.day for d in faturamentos.datas(self.cal, regra, inicio, faturamentos.fim_do_mes(inicio))]

    def test_toda_semana_no_dia_marcado(self):
        self.assertEqual(self.datas(SEXTA, 2026, 9), [4, 11, 18, 25])
        self.assertEqual(self.datas({"dias": [2, 5]}, 2026, 9), [1, 4, 8, 11, 15, 18, 22, 25, 29])
        self.assertEqual(self.datas({"dias": []}, 2026, 9), [])
        self.assertEqual(self.datas(None, 2026, 9), [])

    def test_feriado_antecipa(self):
        # sexta 20/11 (Consciência Negra) conta na quinta 19
        self.assertEqual(self.datas(SEXTA, 2026, 11), [6, 13, 19, 27])
        # segunda 12/10 (Aparecida) conta no sábado 10; a segunda 2/11 (Finados) conta no sábado 31/10, em outubro
        segunda = {"dias": [1], "quinzenal": None}
        self.assertEqual(self.datas(segunda, 2026, 10), [5, 10, 19, 26, 31])
        self.assertEqual(self.datas(segunda, 2026, 11), [9, 16, 23, 30])
        # o 2 de Julho é feriado só na Bahia
        quinta = {"dias": [4]}
        inicio, fim = D(2026, 7, 1), D(2026, 7, 31)
        self.assertEqual(faturamentos.datas(self.cal, quinta, inicio, fim, "BA")[0], D(2026, 7, 1))
        self.assertEqual(faturamentos.datas(self.cal, quinta, inicio, fim, "ES")[0], D(2026, 7, 2))

    def test_quinzenal_de_14_em_14_dias(self):
        regra = {"dias": [5], "quinzenal": D(2026, 10, 2)}
        self.assertEqual(self.datas(regra, 2026, 10), [2, 16, 30])
        self.assertEqual(self.datas(regra, 2026, 11), [13, 27])
        self.assertEqual(self.datas(regra, 2026, 9), [4, 18])  # para trás também
        # a referência vale pela semana dela: uma quarta da mesma semana dá as mesmas sextas
        self.assertEqual(self.datas({"dias": [5], "quinzenal": D(2026, 9, 30)}, 2026, 10), [2, 16, 30])
        self.assertEqual(self.datas({"dias": [5], "quinzenal": D(2026, 10, 9)}, 2026, 10), [9, 23])


class TestPlano(unittest.TestCase):
    def setUp(self):
        self.cal = Calendario()
        self.regras = {1: SEXTA, 2: {"dias": [2], "quinzenal": None}}

    def plano(self, pesos, meses=(D(2026, 9, 1),), regras=None):
        return faturamentos.plano(self.cal, "BA", list(meses), pesos, self.regras if regras is None else regras)

    def test_cada_area_pesa_pelo_tamanho(self):
        # R$ 80.000 nas sextas (4 no mês) e R$ 20.000 nas terças (5): com 1 sexta e 2 terças, 28%
        p = self.plano({1: 80000.0, 2: 20000.0})
        self.assertAlmostEqual(p.fracao(D(2026, 9, 8), 0.5), 0.28)
        self.assertEqual((p.feitos(D(2026, 9, 8)), p.total, p.proximo(D(2026, 9, 8))), (3, 9, D(2026, 9, 11)))
        self.assertEqual(p.fracao(D(2026, 8, 31), 0.0), 0.0)
        self.assertAlmostEqual(p.fracao(D(2026, 9, 30), 1.0), 1.0)
        r = p.resumo(D(2026, 9, 8), 0.5)
        self.assertEqual((r["feitos"], r["total"], r["areas"], r["areas_sem_dia"], r["sem_dia"], r["proximo"]),
                         (3, 9, 2, 0, 0.0, "2026-09-11"))
        self.assertEqual((r["dias"]["2026-09-01"], r["dias"]["2026-09-04"]), (1, 1))

    def test_area_sem_dia_segue_pelos_dias_uteis(self):
        p = self.plano({1: 60000.0, 9: 30000.0, 0: 10000.0})  # a 9 não tem dia; 0 = clientes sem área
        self.assertAlmostEqual(p.resto, 0.4)
        self.assertEqual((p.areas, p.areas_sem_dia, p.total), (3, 2, 4))
        self.assertAlmostEqual(p.fracao(D(2026, 9, 11), 0.5), 0.6 * 2 / 4 + 0.4 * 0.5)

    def test_sem_area_com_dia_nao_ha_plano(self):
        self.assertIsNone(self.plano({9: 1000.0}))
        self.assertIsNone(self.plano({}))
        self.assertIsNone(self.plano({1: 0.0}))
        self.assertIsNone(self.plano({1: 1000.0}, regras={}))

    def test_varios_meses_pesam_pelos_dias_uteis(self):
        # setembro (21 dias úteis na Bahia) e outubro (21): metade para cada mês
        p = self.plano({1: 1000.0}, meses=(D(2026, 9, 1), D(2026, 10, 1)))
        self.assertEqual(p.total, 4 + 5)
        self.assertAlmostEqual(p.fracao(D(2026, 9, 30), 0.5), 0.5)
        self.assertAlmostEqual(p.fracao(D(2026, 10, 2), 0.5), 0.5 + 0.5 / 5)


class TestSugestao(unittest.TestCase):
    def test_dias_com_um_quarto_das_notas(self):
        s = faturamentos.sugestao({D(2026, 9, 4): 900.0, D(2026, 9, 11): 800.0, D(2026, 9, 7): 100.0,
                                   D(2026, 9, 17): 600.0, D(2026, 9, 13): 50.0})  # o domingo 13 não entra
        self.assertEqual((s["dias"], s["ultima"]), ([4, 5], "2026-09-17"))
        self.assertEqual(s["partes"], {"1": 0.0417, "4": 0.25, "5": 0.7083})
        # sem nenhum dia com um quarto das notas, fica o maior
        espalhado = {D(2026, 9, d): v for d, v in ((7, 21.0), (8, 20.0), (9, 20.0), (10, 20.0), (11, 19.0))}
        self.assertEqual(faturamentos.sugestao(espalhado)["dias"], [1])
        self.assertIsNone(faturamentos.sugestao({}))
        self.assertIsNone(faturamentos.sugestao({D(2026, 9, 4): -10.0}))


class TestPaginaMetas(unittest.TestCase):
    """THAIS (BA) tem a PADARIA DA MARIA na área 2, com R$ 4.000 em agosto (a base de setembro). Em setembro ela
    faturou R$ 4.750 líquidos (meta de R$ 6.000) e 238 de mussarela (meta de 300)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        self.calc = self.montar()

    def montar(self, pasta=None, **opcoes):
        calc = criar_calc(pasta or self.pasta, fora=(999,), **opcoes)
        # terça 15/9 de manhã: o ritmo conta até a segunda 14/9 (9 dos 21 dias úteis da Bahia; 2 das 4 sextas)
        calc.cache.info.update(data_ref="2026-09-15", banco_copia="2026-09-15T08:00")
        calc.faturamento_areas = lambda: {2: SEXTA}
        return calc

    def tearDown(self):
        self.calc.cache._con.close()
        self._tmp.cleanup()

    def test_ritmo_do_vendedor_pelos_faturamentos(self):
        d = self.calc.visao("ba", [(2026, 9)])
        c = d["calendario"]
        self.assertEqual((c["ritmo_ate"], c["dias_decorridos"], c["dias_uteis"]), ("2026-09-14", 9, 21))
        self.assertAlmostEqual(c["ritmo"], 9 / 21)  # o calendário da aba segue pelos dias úteis
        f = c["faturamentos"]
        self.assertEqual((f["vendedores"], f["de"], f["feitos"], f["total"], f["ritmo"], f["areas_sem_dia"]),
                         (1, 1, 2, 4, 0.5, 0))
        self.assertEqual(f["dias"], {"2026-09-04": 1, "2026-09-11": 1, "2026-09-18": 1, "2026-09-25": 1})
        thais, = d["linhas"]
        self.assertEqual((thais["faturamentos"]["feitos"], thais["faturamentos"]["total"],
                          thais["faturamentos"]["ritmo"], thais["faturamentos"]["proximo"]), (2, 4, 0.5, "2026-09-18"))
        fat = thais["faturamento"]
        self.assertEqual((fat["realizado"], fat["meta"], fat["ritmo"], fat["esperado"], fat["status"], fat["projecao"]),
                         (4750.0, 6000.0, 0.5, 3000.0, "no_ritmo", 9500.0))
        # o "necessário por dia útil" continua pelos dias úteis que restam; os clientes usam o mesmo ritmo
        self.assertAlmostEqual(thais["clientes"]["falta_por_dia"], 1 / 12)
        self.assertEqual(thais["clientes"]["esperado"], 1.0)
        # o total da aba tem o ritmo do vendedor (a média com o peso da meta), e a corrida sobe nas sextas
        self.assertEqual((d["indicadores"]["faturamento"]["esperado"], d["indicadores"]["faturamento"]["ritmo"]),
                         (3000.0, 0.5))
        ritmo = {x["data"]: x["ritmo"] for x in d["diario"]}
        self.assertEqual((ritmo["2026-09-03"], ritmo["2026-09-04"], ritmo["2026-09-10"], ritmo["2026-09-11"],
                          ritmo["2026-09-25"], ritmo["2026-09-30"]), (0.0, 0.25, 0.25, 0.5, 1.0, 1.0))

    def test_antes_do_primeiro_faturamento(self):
        self.calc.cache.info.update(data_ref="2026-09-03", banco_copia="2026-09-04T08:00")
        thais, = self.calc.visao("ba", [(2026, 9)])["linhas"]
        self.assertEqual((thais["faturamentos"]["feitos"], thais["faturamento"]["ritmo"], thais["faturamento"]["esperado"],
                          thais["faturamento"]["projecao"], thais["faturamento"]["status"]),
                         (0, 0.0, 0.0, None, "no_ritmo"))

    def test_abaixo_do_ritmo_com_mais_faturamentos_feitos(self):
        # quarta 23/9 de manhã: 3 das 4 sextas já foram (75%); com 79% da meta, segue no ritmo. Na terça 29/9 as 4
        # sextas já foram: o alvo é 100% e os 79% ficam abaixo, com dois dias úteis ainda por vir
        self.calc.cache.info.update(data_ref="2026-09-22", banco_copia="2026-09-23T08:00")
        thais, = self.calc.visao("ba", [(2026, 9)])["linhas"]
        self.assertEqual((thais["faturamento"]["ritmo"], thais["faturamento"]["status"]), (0.75, "no_ritmo"))
        self.calc.cache.info.update(data_ref="2026-09-28", banco_copia="2026-09-29T08:00")
        d = self.calc.visao("ba", [(2026, 9)])
        thais, = d["linhas"]
        self.assertEqual((thais["faturamento"]["ritmo"], thais["faturamento"]["status"]), (1.0, "abaixo"))
        self.assertAlmostEqual(d["calendario"]["ritmo"], 19 / 21)  # pelos dias úteis ainda faltariam dois dias

    def test_area_sem_dia_entra_pelos_dias_uteis(self):
        self.calc.cache._con.close()
        (self.pasta / "outra").mkdir()
        self.calc = self.montar(self.pasta / "outra", clientes_extras=[(50, "MERCADO NOVO", BA, "ITABELA", "BA", 0, D(2024, 1, 1))],
                                vendas_extras=[(D(2026, 8, 5), BA, 50, "CLIENTE", 32, 1000.0, 50.0)])
        d = self.calc.visao("ba", [(2026, 9)])
        thais, = d["linhas"]
        f = thais["faturamentos"]  # R$ 4.000 na área 2 (sextas) e R$ 1.000 na área 1, sem dia de faturamento
        self.assertEqual((f["feitos"], f["total"], f["areas"], f["areas_sem_dia"], f["sem_dia"]), (2, 4, 2, 1, 0.2))
        self.assertAlmostEqual(thais["faturamento"]["ritmo"], 0.8 * 0.5 + 0.2 * 9 / 21)
        self.assertEqual(d["calendario"]["faturamentos"]["areas_sem_dia"], 1)

    def test_sem_dia_configurado_segue_pelos_dias_uteis(self):
        for areas in (None, lambda: {}, lambda: {7: SEXTA}):  # sem a ligação, sem nenhuma área, só áreas de outros
            self.calc.faturamento_areas = areas
            d = self.calc.visao("ba", [(2026, 9)])
            thais, = d["linhas"]
            self.assertIsNone(d["calendario"]["faturamentos"])
            self.assertIsNone(thais["faturamentos"])
            self.assertAlmostEqual(thais["faturamento"]["ritmo"], 9 / 21)
            self.assertAlmostEqual(thais["faturamento"]["projecao"], 4750.0 / 9 * 21)
            self.assertAlmostEqual(d["diario"][3]["ritmo"], 4 / 21)

    def test_espirito_santo_nao_muda(self):
        self.calc.faturamento_areas = lambda: {1: SEXTA, 2: SEXTA}
        d = self.calc.visao("es", [(2026, 9)])
        self.assertIsNone(d["calendario"]["faturamentos"])
        self.assertIsNone(d["linhas"][0]["faturamentos"])
        self.assertAlmostEqual(d["linhas"][0]["faturamento"]["ritmo"], d["calendario"]["ritmo"])

    def test_mes_encerrado_nao_muda(self):
        self.calc.cache.info.update(data_ref="2026-09-30", banco_copia="2026-10-01T07:00")
        d = self.calc.visao("ba", [(2026, 9)])
        thais, = d["linhas"]
        self.assertEqual((d["calendario"]["situacao"], thais["faturamento"]["status"], thais["faturamento"]["esperado"],
                          thais["faturamento"]["projecao"]), ("fechado", "abaixo", 6000.0, 4750.0))
        self.assertEqual((thais["faturamentos"]["feitos"], thais["faturamentos"]["total"]), (4, 4))

    def test_produtos_ba(self):
        d = self.calc.visao("produtos_ba", [(2026, 9)])
        f = d["calendario"]["faturamentos"]
        self.assertEqual((f["feitos"], f["total"], f["ritmo"]), (2, 4, 0.5))
        mussarela = next(p for p in d["produtos"] if p["id"] == 32)
        celula = mussarela["por_vendedor"][str(BA)]
        self.assertEqual((celula["meta"], celula["realizado"], celula["ritmo"], celula["esperado"], celula["status"]),
                         (300.0, 238.0, 0.5, 150.0, "no_ritmo"))
        self.assertEqual((mussarela["total"]["ritmo"], mussarela["total"]["esperado"]), (0.5, 150.0))
        self.assertEqual(d["resumo_vendedores"][0]["faturamentos"]["feitos"], 2)


if __name__ == "__main__":
    unittest.main()
