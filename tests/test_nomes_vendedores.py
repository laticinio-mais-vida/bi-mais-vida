"""O nome do vendedor em todo o painel é o do cadastro do ERP ("RUBENS - ES"), não o da planilha de metas ("RUBENS"):
bi/metas.py Calculadora.nomes_vendedores, a função que as páginas recebem (Projetor._nomes_vendedores). Usa o cache
sintético de tests/apoio.py (no ERP: RUBENS - ES, THAIS - CENTRAL, EDIR - PS; na planilha: RUBENS e THAIS)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bi.metas import nome_vendedor
from tests.apoio import BA, D, EDIR, ES, criar_calc

SO_NA_PLANILHA = 777  # um vendedor apagado do cadastro do ERP


class TestNomeVendedor(unittest.TestCase):
    def test_o_nome_do_erp_so_sem_os_espacos_repetidos(self):
        self.assertEqual(nome_vendedor("RONY -  PS"), "RONY - PS")
        self.assertEqual(nome_vendedor(" RICARDO\xa0ES "), "RICARDO ES")
        self.assertEqual(nome_vendedor("FRANQUELINR13 - ITABELA"), "FRANQUELINR13 - ITABELA")  # sem mexer nas letras
        self.assertEqual((nome_vendedor(None), nome_vendedor("  ")), ("", ""))


class TestNomesDosVendedores(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.calc = criar_calc(Path(self._tmp.name))
        self.calc.metas.dados().append(
            {"mes": D(2026, 9, 1), "id_vendedor": SO_NA_PLANILHA, "vendedor": "FULANO  DE TAL", "meta_fat": 0.0,
             "meta_mus": 0.0, "meta_out": 0.0, "meta_cli": 1.0})

    def tearDown(self):
        self._tmp.cleanup()

    def test_o_do_cadastro_do_erp_e_a_planilha_so_para_quem_nao_esta_nele(self):
        nomes = self.calc.nomes_vendedores()
        self.assertEqual((nomes[ES], nomes[BA], nomes[EDIR]), ("RUBENS - ES", "THAIS - CENTRAL", "EDIR - PS"))
        self.assertEqual(nomes[SO_NA_PLANILHA], "FULANO DE TAL")

    def test_a_pagina_metas_mostra_o_nome_do_erp(self):
        d = self.calc.visao("es", [(2026, 9)])  # o vendedor fora do cadastro entra no ES (sem supervisor no ERP)
        self.assertEqual({x["id"]: x["nome"] for x in d["linhas"]}, {ES: "RUBENS - ES", SO_NA_PLANILHA: "FULANO DE TAL"})
        self.assertEqual({x["id"]: x["nome"] for x in d["vendedores"]},
                         {ES: "RUBENS - ES", SO_NA_PLANILHA: "FULANO DE TAL"})
        self.assertNotIn("nome_planilha", d["linhas"][0])
        p = self.calc.visao("produtos_ba", [(2026, 9)])
        self.assertEqual([x["nome"] for x in p["colunas"]], ["THAIS - CENTRAL"])
        catalogo = {v["id"]: v["nome"] for v in self.calc.vendedores_catalogo()}
        self.assertEqual((catalogo[ES], catalogo[BA], catalogo[SO_NA_PLANILHA]),
                         ("RUBENS - ES", "THAIS - CENTRAL", "FULANO DE TAL"))


if __name__ == "__main__":
    unittest.main()
