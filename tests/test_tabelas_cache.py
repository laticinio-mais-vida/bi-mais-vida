"""As tabelas do cache que ficam fora do recorte do Assistente (bi/tabelas_cache.py): cada uma com o corte da página de
onde vem, com os nomes do recorte e lidas pelo consultar_sql de sempre. Não precisam do banco de teste.

Rodar na raiz do projeto: python -m unittest tests.test_tabelas_cache
"""
from __future__ import annotations

import datetime as dt
import re
import tempfile
import unittest
from pathlib import Path

from bi.acesso import PAGINAS
from bi.assistente import ESQUEMA, Ferramentas, TabelasExtras
from bi.tabelas_cache import COMISSAO, FALTA, TABELAS, TODOS, TabelasDoCache, colunas_de
from tests.apoio import BA, EDIR, ES, criar_assistente, criar_calc

D = dt.date
T = dt.datetime
ADMIN = {"id": 1, "login": "chefe", "nome": "Chefe", "papel": "admin"}
# (data, vendedor, cliente, tipo, produto, motivo, valor, quantidade)
BRINDES = [
    (D(2026, 9, 2), ES, 1, "CLIENTE", 32, 16, 40.0, 2.0),          # vencido: troca
    (D(2026, 9, 3), ES, 1, "CLIENTE", 27, 26, 15.0, 3.0),          # degustação: não é troca
    (D(2026, 9, 4), BA, 2, "CLIENTE", 32, 25, 80.0, 4.0),          # doação, da BA
    (D(2026, 9, 5), ES, 9, "FORNECEDOR", 32, 18, 900.0, 45.0),     # transferência a um fornecedor
    (D(2026, 3, 9), ES, 3, "CLIENTE", 27, 0, 5.0, 1.0),            # sem motivo (antes de o ERP pedir)
]
# (id, data, criado em, entrega, cliente, tipo, vendedor, tipo do pedido, status, nome do status, cancelada, origem,
#  venda, brinde, nota, total, desconto, peso)
PEDIDOS = [
    (501, D(2026, 9, 2), T(2026, 9, 2, 8), D(2026, 9, 3), 1, "CLIENTE", ES, "PEDIDOVENDA", "V", "Venda", False, "F",
     7001, None, "055770", 1300.0, 0.0, 52.0),
    (502, D(2026, 9, 3), T(2026, 9, 3, 9), D(2026, 9, 4), 2, "CLIENTE", BA, "PEDIDOVENDA", "C", "Cancelado", True, "C",
     None, None, None, 400.0, 0.0, 20.0),
    (503, D(2026, 9, 4), T(2026, 9, 4, 9), D(2026, 9, 5), 1, "CLIENTE", ES, "PEDIDOBRINDE", "B", "Brinde", False, "F",
     None, 8001, "055771", 40.0, 0.0, 2.0),
]
ITENS = [(501, 32, 50.0, 26.0, 28.0, 100.0, 1300.0), (502, 32, 20.0, 20.0, 20.0, 0.0, 400.0),
         (503, 32, 2.0, 20.0, 20.0, 0.0, 40.0)]
# comissão das vendas (data, vendedor, tipo, produto, valor, comissão) e os % de hoje (vendedor, produto, %)
COMISSOES = [(D(2026, 9, 2), ES, "CLIENTE", 32, 1000.0, 25.0), (D(2026, 9, 3), BA, "CLIENTE", 32, 5000.0, 100.0)]
PERCENTUAIS = [(ES, 32, 2.5), (BA, 32, 2.0)]
# comissão de promotor (tipo, data, promotor, vendedor da nota, tipo do cliente, produto, motivo, cancelada, valor,
# comissão): o 301 é ligado ao ES, o 302 a ninguém
PROMOTORES_LINHAS = [("venda", D(2026, 9, 2), 301, 77, "CLIENTE", 32, None, None, 300.0, 3.0),
                     ("devolucao", D(2026, 9, 9), 301, 77, "CLIENTE", 32, 3, False, 30.0, 0.0),
                     ("venda", D(2026, 9, 2), 302, 77, "CLIENTE", 27, None, None, 100.0, 1.0)]
PROMOTORES = [(301, "SAMIRA - VENDA CALL CENTER", 0), (302, "JAMILLE PROMOTOR", 1)]
LIGACAO = {301: ES}


class TestCatalogo(unittest.TestCase):
    def test_esquema_descreve_todas_as_tabelas_e_colunas(self):
        nomes = list(TABELAS)
        fim_do_bloco = ESQUEMA.index("\nTabelas do painel")
        for k, nome in enumerate(nomes):
            inicio = ESQUEMA.index(f"\n{nome} — ")
            fim = min([ESQUEMA.index(f"\n{n} — ") for n in nomes[k + 1:k + 2]] or [fim_do_bloco])
            trecho = ESQUEMA[inicio:fim]
            faltam = [c for c in colunas_de(nome) if not re.search(rf"\b{c}\b", trecho)]
            self.assertFalse(faltam, f"o ESQUEMA de bi/assistente.py não descreve {faltam} de {nome}")

    def test_requisitos_e_o_que_nunca_entra(self):
        for nome, (requisito, colunas, metodo, visao) in TABELAS.items():
            self.assertTrue(requisito in (TODOS, COMISSAO) or all(p in PAGINAS for p in requisito), nome)
            self.assertTrue(hasattr(TabelasDoCache, metodo), nome)
            self.assertIn(nome, FALTA)
            self.assertIn("{dados}", visao)
            for proibida in ("cpf", "senha", "endereco", "telefone"):
                self.assertNotIn(proibida, (colunas + visao).lower(), nome)


class Base(unittest.TestCase):
    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.calc = criar_calc(Path(self._pasta.name), linhas_brindes=BRINDES, linhas_pedidos_detalhe=PEDIDOS,
                               linhas_pedidos_itens=ITENS, linhas_comissao=COMISSOES, percentuais=PERCENTUAIS,
                               linhas_promotores=PROMOTORES_LINHAS, percentuais_promotores=[(301, 32, 1.0)],
                               promotores=PROMOTORES, **self.opcoes())
        self.tabelas = TabelasDoCache(self.calc, lambda: dict(LIGACAO))
        self.assistente = criar_assistente(Path(self._pasta.name), self.calc)

    def opcoes(self) -> dict:
        return {}

    def tearDown(self):
        self.calc.cache._con.close()
        self._pasta.cleanup()

    @staticmethod
    def pessoa(paginas, abas=None) -> dict:
        return {"id": 2, "login": "ana", "nome": "Ana", "papel": "visualizador", "paginas": paginas,
                "premiacoes": {"abas": abas or [], "supervisores": []}}

    def executar(self, quem: dict, sql: str, ids=None) -> tuple[dict, dict]:
        """O resultado do consultar_sql da IA para a pessoa (ids: os vendedores do acesso; None = todos)."""
        ids = None if ids is None else frozenset(ids)
        abas = None if quem["papel"] == "admin" else quem["premiacoes"]["abas"]
        quadros = None if quem["papel"] == "admin" else quem["premiacoes"].get("comissao")
        paginas = list(PAGINAS) if quem["papel"] == "admin" else quem["paginas"]
        tabelas, negadas = self.tabelas.extras(quem, paginas, abas, lambda: ids, quadros)
        f = Ferramentas(self.assistente.recorte(ids, credito="credito" in paginas), self.calc, self.assistente.cfg,
                        None, extras=TabelasExtras(tabelas, negadas))
        try:
            return f.executar("consultar_sql", {"sql": sql, "objetivo": "teste"})
        finally:
            f.fechar()

    def consultar(self, quem: dict, sql: str, ids=None) -> list[dict]:
        r, p = self.executar(quem, sql, ids)
        self.assertIsNone(p["erro"], sql)
        return [dict(zip(r["colunas"], linha)) for linha in r["linhas"]]

    def erro(self, quem: dict, sql: str, ids=None) -> str:
        r, p = self.executar(quem, sql, ids)
        self.assertIsNotNone(p["erro"], sql)
        return p["erro"]


class TestTabelas(Base):
    def test_colunas_da_visao_sao_as_do_esquema(self):
        for nome in TABELAS:
            linhas = self.consultar(ADMIN, f"SELECT column_name FROM (DESCRIBE {nome})")
            self.assertEqual([r["column_name"] for r in linhas], colunas_de(nome), nome)

    def test_brindes_com_nomes_motivo_e_troca(self):
        linhas = self.consultar(ADMIN, "SELECT data, vendedor, cliente, tipo_cliente, produto, motivo, troca, valor "
                                       "FROM brindes ORDER BY data")
        self.assertEqual([(r["cliente"], r["motivo"], r["troca"]) for r in linhas], [
            ("ACOUGUE SAO JOSE", "Sem motivo", False), ("MERCADO DO JOAO", "Motivo 16", True),
            ("MERCADO DO JOAO", "Motivo 26", False), ("PADARIA DA MARIA", "Motivo 25", False),
            ("Fornecedor cód. 9", "Motivo 18", False)])
        self.assertEqual(linhas[1]["vendedor"], "Rubens")  # o nome do recorte (o do ERP no painel)
        self.assertEqual(linhas[1]["produto"], "QUEIJO MUSSARELA 4KG")
        self.assertEqual(linhas[1]["data"], "2026-09-02")  # data, e não data e hora
        # "os brindes que não são troca dos últimos 3 meses", o pedido que começou isto
        total, = self.consultar(ADMIN, "SELECT round(SUM(valor), 2) AS v FROM brindes "
                                       "WHERE NOT troca AND data >= DATE '2026-07-01'")
        self.assertEqual(total["v"], 995.0)

    def test_brindes_so_dos_vendedores_do_acesso(self):
        linhas = self.consultar(self.pessoa(["assistente"]), "SELECT DISTINCT id_vendedor FROM brindes", ids={BA})
        self.assertEqual(linhas, [{"id_vendedor": BA}])

    def test_devolucoes_notas_batem_com_devolucoes(self):
        notas = self.consultar(ADMIN, "SELECT COUNT(DISTINCT id_devolucao) AS n, SUM(valor) AS v, "
                                      "SUM(CASE WHEN desconta THEN valor ELSE 0 END) AS d FROM devolucoes_notas")
        devol = self.consultar(ADMIN, "SELECT SUM(valor) AS v, SUM(CASE WHEN desconta THEN valor ELSE 0 END) AS d "
                                      "FROM devolucoes")
        self.assertEqual(notas[0]["n"], 4)
        self.assertEqual((notas[0]["v"], notas[0]["d"]), (devol[0]["v"], devol[0]["d"]))

    def test_pedidos_e_itens_so_dos_vendedores_do_acesso(self):
        sql = ("SELECT d.id_pedido, d.vendedor, d.cliente, d.status_nome, i.produto, i.total FROM pedidos_venda_detalhe d "
               "JOIN pedidos_venda_itens i USING (id_pedido) ORDER BY 1")
        self.assertEqual([r["id_pedido"] for r in self.consultar(ADMIN, sql)], [501, 502, 503])
        do_es = self.consultar(self.pessoa(["assistente"]), sql, ids={ES})
        self.assertEqual([(r["id_pedido"], r["status_nome"]) for r in do_es], [(501, "Venda"), (503, "Brinde")])
        itens = self.consultar(self.pessoa(["assistente"]), "SELECT DISTINCT id_pedido FROM pedidos_venda_itens "
                                                            "ORDER BY 1", ids={ES})
        self.assertEqual([r["id_pedido"] for r in itens], [501, 503])  # o 502 é da BA

    def test_parcelas_pelo_corte_de_cada_pagina(self):
        sql = "SELECT id_titulo, id_vendedor, id_vendedor_carteira FROM parcelas_receber ORDER BY id_parcela"
        motivo = self.erro(self.pessoa(["assistente"]), sql, ids={ES})
        self.assertIn("Reavaliação de Crédito ou a página Inadimplência", motivo)
        # O cliente 1 é da carteira do ES e tem o título 104 de um vendedor da BA.
        credito = self.consultar(self.pessoa(["assistente", "credito"]), sql, ids={BA})
        self.assertEqual({r["id_titulo"] for r in credito}, {104, 201})  # pelo vendedor do título
        inad = self.consultar(self.pessoa(["assistente", "inadimplencia"]), sql, ids={BA})
        self.assertEqual({r["id_titulo"] for r in inad}, {201})  # pela carteira: o cliente 2 é da BA
        os_dois = self.consultar(self.pessoa(["assistente", "credito", "inadimplencia"]), sql, ids={BA})
        self.assertEqual({r["id_titulo"] for r in os_dois}, {104, 201})

    def test_parcelas_com_as_contas_da_inadimplencia(self):
        linhas = {r["id_parcela"]: r for r in self.consultar(ADMIN, "SELECT * FROM parcelas_receber")}
        p = linhas[1032]  # a 2ª do 103, em aberto há 8 dias (o dia da cópia é 01/10)
        self.assertEqual((p["saldo"], p["dias_atraso"], p["situacao"], p["quitacao"], p["prazo"]),
                         (650.0, 8, "inadimplente", None, "28 DIAS"))
        p = linhas[1051]  # vencimento mudou de 19/10 para 26/10; R$ 100 pagos em parte
        self.assertEqual((p["saldo"], p["parcial"], p["vencimento_anterior"], p["situacao"]),
                         (300.0, True, "2026-10-19", "a vencer"))
        self.assertIsNone(linhas[1021]["vencimento_anterior"])  # não mudou
        self.assertEqual((linhas[1022]["juros"], linhas[1022]["dias_atraso"], linhas[1022]["situacao"]),
                         (5.0, 8, "quitada"))
        self.assertEqual(linhas[1032]["cliente"], "MERCADO DO JOAO")

    def test_cnpj_so_com_o_credito(self):
        sql = "SELECT id_cliente, cnpj FROM clientes_cnpj ORDER BY 1"
        self.assertIn("Reavaliação de Crédito", self.erro(self.pessoa(["assistente", "inadimplencia"]), sql, ids={BA}))
        linhas = self.consultar(self.pessoa(["assistente", "credito"]), sql, ids={BA})
        # o 2 é da carteira da BA; o 1 tem um título (104) de vendedor da BA
        self.assertEqual([r["id_cliente"] for r in linhas], [1, 2])
        self.assertEqual([r["id_cliente"] for r in self.consultar(self.pessoa(["assistente", "credito"]), sql,
                                                                   ids={EDIR})], [])

    def test_comissao_so_com_a_aba(self):
        sql = "SELECT id_vendedor, comissao FROM comissoes_vendas"
        self.assertIn("aba Comissão", self.erro(self.pessoa(["assistente", "premiacoes"], ["vendedores"]), sql))
        self.assertIn("aba Comissão", self.erro(self.pessoa(["assistente"], ["comissao"]), sql))
        ana = self.pessoa(["assistente", "premiacoes"], ["comissao"])
        self.assertEqual(self.consultar(ana, sql, ids={ES}), [{"id_vendedor": ES, "comissao": 25.0}])
        self.assertEqual(len(self.consultar(ADMIN, sql)), 2)
        # só com os três quadros da aba (linha a linha, mostrariam o que um quadro tirado esconde)
        for quadros in (["vendedores"], ["vendedores", "produtos"], ["terceirizados"]):
            ana["premiacoes"]["comissao"] = quadros
            with self.subTest(quadros=quadros):
                self.assertIn("três quadros", self.erro(ana, sql))
        ana["premiacoes"]["comissao"] = ["vendedores", "produtos", "terceirizados"]
        self.assertEqual(self.consultar(ana, sql, ids={ES}), [{"id_vendedor": ES, "comissao": 25.0}])

    def test_promotores_so_os_ligados_aos_vendedores_do_acesso(self):
        ana = self.pessoa(["assistente", "premiacoes"], ["comissao"])
        sql = ("SELECT id_promotor, promotor, vendedor_ligado, vendedor, tipo, motivo, comissao FROM comissoes_promotores "
               "ORDER BY id_promotor, data")
        do_es = self.consultar(ana, sql, ids={ES})
        self.assertEqual([(r["id_promotor"], r["tipo"], r["vendedor_ligado"]) for r in do_es],
                         [(301, "venda", "Rubens"), (301, "devolucao", "Rubens")])
        self.assertEqual((do_es[0]["promotor"], do_es[0]["motivo"], do_es[1]["motivo"]),
                         ("SAMIRA - VENDA CALL CENTER", None, "VENCIDO"))
        self.assertEqual(self.consultar(ana, sql, ids={BA}), [])
        todos = self.consultar(ADMIN, sql)  # o administrador vê também o promotor sem ligação
        self.assertEqual({(r["id_promotor"], r["vendedor_ligado"]) for r in todos}, {(301, "Rubens"), (302, None)})
        promotores = self.consultar(ADMIN, "SELECT id_promotor, inativo, id_vendedor_ligado FROM promotores ORDER BY 1")
        self.assertEqual([tuple(r.values()) for r in promotores], [(301, False, ES), (302, True, None)])
        self.assertEqual(self.consultar(ana, "SELECT id_promotor, pct FROM comissoes_percentuais_promotores", ids={ES}),
                         [{"id_promotor": 301, "pct": 1.0}])

    def test_tabela_montada_uma_vez_por_pergunta_e_solta_no_fim(self):
        tabelas, negadas = self.tabelas.extras(ADMIN, list(PAGINAS), None, lambda: None)
        chamadas = []
        colunas, carregar, visao = tabelas["brindes"]
        tabelas["brindes"] = (colunas, lambda: chamadas.append(1) or carregar(), visao)
        recorte = self.assistente.recorte(None, True)
        f = Ferramentas(recorte, self.calc, self.assistente.cfg, None, extras=TabelasExtras(tabelas, negadas))
        for _ in range(2):
            r, p = f.executar("consultar_sql", {"sql": "SELECT COUNT(*) AS n FROM brindes", "objetivo": ""})
            self.assertEqual(r["linhas"], [[5]])
        self.assertEqual(len(chamadas), 1)
        f.fechar()
        outro = recorte.cursor()  # outra pergunta não enxerga a tabela da anterior
        self.assertFalse(outro.execute("SELECT COUNT(*) FROM duckdb_tables() WHERE table_name = '_brindes'")
                         .fetchone()[0])
        outro.close()

    def test_arquivo_le_a_tabela_do_cache(self):
        tabelas, negadas = self.tabelas.extras(ADMIN, list(PAGINAS), None, lambda: None)
        conteudo, nome, tipo = self.assistente.arquivo(
            ADMIN, {"formato": "excel", "titulo": "Brindes", "sql": "SELECT cliente AS \"Cliente\", motivo AS \"Motivo\", "
                                                                     "valor AS \"Valor (R$)\" FROM brindes WHERE NOT troca"},
            "texto", None, None, True, extras=TabelasExtras(tabelas, negadas))
        self.assertTrue(conteudo and nome.endswith(".xlsx"))


class TestSemOsDados(Base):
    def opcoes(self) -> dict:
        return {"brindes": False, "comissao_promotores": False}

    def test_avisa_que_ainda_nao_chegaram(self):
        self.assertIn("os brindes ainda não chegaram", self.erro(ADMIN, "SELECT * FROM brindes"))
        self.assertIn("a comissão de promotor ainda não chegou", self.erro(ADMIN, "SELECT * FROM promotores"))
        self.assertEqual(len(self.consultar(ADMIN, "SELECT * FROM comissoes_vendas")), 2)  # as outras seguem


class TestEmPartes(Base):
    def test_partes_trazem_todas_as_linhas(self):
        partes = list(self.calc.cache.em_partes("SELECT * FROM range(5000) t(n)", linhas=2048))
        self.assertEqual([len(p) for p in partes], [2048, 2048, 904])
        self.assertEqual(self.calc.cache.consulta("SELECT COUNT(*) FROM brindes_clientes_itens"), [(5,)])


if __name__ == "__main__":
    unittest.main()
