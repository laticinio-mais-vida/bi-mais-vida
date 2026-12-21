"""Reavaliação de Crédito (bi/credito.py): os cartões da página do Power BI contra as contas feitas à mão nos títulos
de tests/apoio.py (TITULOS, LIMITES e PARCELAS), com as diferenças aprovadas (pontualidade em fração, restante sem o
período, limite só com cliente, vários clientes somados, parcelas pagas descontadas do que está em aberto), a
ordenação da tabela e os dados de crédito no Assistente, só para quem tem a página.

Rodar na raiz do projeto: python -m unittest discover -s tests
"""
from __future__ import annotations

import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import duckdb

from bi import credito as modulo
from bi.assistente import Ferramentas
from bi.credito import Credito
from tests.apoio import BA, EDIR, ES, NOMES, PARCELAS_UMA_A_UMA, criar_assistente, criar_calc

D = dt.date


class Base(unittest.TestCase):
    credito_no_cache = True
    parcelas_no_cache = True
    parcelas_uma_a_uma_no_cache = True
    bloqueios_no_cache = True
    cnpj_no_cache = True
    titulos_extras = ()
    parcelas_extras = ()
    linhas_parcelas = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        self.calc = criar_calc(self.pasta, credito=self.credito_no_cache, parcelas=self.parcelas_no_cache,
                               bloqueios=self.bloqueios_no_cache, parcelas_detalhe=self.parcelas_uma_a_uma_no_cache,
                               cnpj=self.cnpj_no_cache,
                               titulos_extras=self.titulos_extras, parcelas_extras=self.parcelas_extras,
                               linhas_parcelas=self.linhas_parcelas)
        self.credito = Credito(self.calc.cache, lambda: dict(NOMES))

    def tearDown(self):
        self.calc.cache._con.close()
        self._tmp.cleanup()

    def ids(self, **args) -> list[int]:
        """Os boletos da tabela, na ordem."""
        return [t["id"] for t in self.credito.calcular(**args)["titulos"]["linhas"]]


class TestCartoes(Base):
    def test_cliente_sem_periodo(self):
        d = self.credito.calcular([1])
        self.assertEqual(d["hoje"], D(2026, 10, 1))  # o dia da extração
        self.assertTrue(d["por_parcela"])
        k = d["cartoes"]
        self.assertEqual((k["valor"], k["quantidade"], k["unidade"]), (4000.0, 6, "parcelas"))  # compras: títulos
        self.assertAlmostEqual(k["ticket"], 4000 / 6)
        # parcelas quitadas: a do 101, as 2 do 102, a 1ª do 103 e a do 106; só a 2ª do 102 (8 dias) passou dos 7 dias
        self.assertEqual((k["quitados"], k["quitados_atrasados"]), (5, 1))
        self.assertAlmostEqual(k["pontualidade"], 4 / 5)
        # parcela em aberto vencida antes de 24/09: só a 2ª do 103 (a do 104 vence em 24/09, 7 dias), pelo que falta
        # dela (R$ 650; a 1ª, paga, não entra)
        self.assertEqual(k["inadimplencia"], 650.0)
        c = d["clientes"][0]
        self.assertEqual((c["nome"], c["carteira"], c["prazo"], c["limite"]), ("MERCADO DO JOAO", "Rubens", "28 DIAS", 5000.0))
        # em aberto: 103 + 104 + 105 = 1.900, menos as parcelas pagas do 103 (650) e do 105 (100)
        self.assertEqual((c["qtd_abertos"], c["titulos_abertos"], c["pago_parcelas"], c["em_aberto"], c["restante"]),
                         (3, 1900.0, 750.0, 1150.0, 3850.0))
        self.assertAlmostEqual(c["usado"], 0.23)
        self.assertEqual(d["credito"]["restante"], 3850.0)
        self.assertEqual(d["avisos"], [])

    def test_mes_sem_ano_vale_para_todos_os_anos(self):
        k = self.credito.calcular([1], mes=9)["cartoes"]
        self.assertEqual((k["valor"], k["quantidade"]), (2500.0, 4))  # 103, 104, 105 e o 106 de setembro de 2025
        self.assertEqual(k["pontualidade"], 1.0)  # o 106 foi pago 7 dias depois: ainda pontual
        k = self.credito.calcular([1], mes=9, ano=2026)["cartoes"]
        # 103, 104 e 105: nenhum título quitado, mas a 1ª parcela do 103 foi paga no dia
        self.assertEqual((k["valor"], k["quantidade"], k["pontualidade"], k["quitados"]), (1900.0, 3, 1.0, 1))
        self.assertEqual(self.credito.calcular([1], ano=2025)["cartoes"]["valor"], 600.0)

    def test_restante_ignora_o_periodo_e_o_vendedor(self):
        d = self.credito.calcular([1], mes=8, ano=2026, vendedor=BA)
        self.assertEqual(d["cartoes"]["quantidade"], 0)
        self.assertEqual((d["clientes"][0]["em_aberto"], d["clientes"][0]["restante"]), (1150.0, 3850.0))

    def test_vendedor_do_titulo(self):
        d = self.credito.calcular([1], vendedor=BA)
        self.assertEqual((d["cartoes"]["valor"], [t["id"] for t in d["titulos"]["linhas"]]), (200.0, [104]))
        self.assertEqual(self.credito.calcular(vendedor=EDIR)["cartoes"]["valor"], 710.0)

    def test_passou_do_limite_e_sem_limite(self):
        c = self.credito.calcular([2])["clientes"][0]
        self.assertEqual((c["restante"], c["prazo"]), (-500.0, "A VISTA"))
        self.assertAlmostEqual(c["usado"], 1.25)
        c = self.credito.calcular([4])["clientes"][0]
        self.assertEqual((c["limite"], c["usado"], c["prazo"], c["restante"]), (0.0, None, None, 0.0))
        d = self.credito.calcular([3])  # cliente sem título nenhum
        self.assertEqual((d["clientes"][0]["restante"], d["cartoes"]["quantidade"], d["cartoes"]["ticket"]),
                         (1000.0, 0, None))

    def test_varios_clientes_somam(self):
        d = self.credito.calcular([2, 1, 2])  # repetido conta uma vez, na ordem da escolha
        self.assertEqual([c["id"] for c in d["clientes"]], [2, 1])
        self.assertEqual(d["filtros"]["clientes"], [2, 1])
        s = d["credito"]
        self.assertEqual((s["limite"], s["qtd_abertos"], s["em_aberto"], s["pago_parcelas"], s["restante"]),
                         (7000.0, 4, 3650.0, 750.0, 3350.0))
        self.assertAlmostEqual(s["usado"], 3650 / 7000)
        self.assertEqual((s["prazos"], s["carteiras"]), (["28 DIAS", "A VISTA"], ["Rubens", "Thais"]))
        self.assertEqual((d["cartoes"]["valor"], d["cartoes"]["quantidade"]), (6500.0, 7))
        self.assertEqual(d["cartoes"]["inadimplencia"], 3150.0)  # a 2ª parcela do 103 (650) + o 201 (2.500)

    def test_sem_cliente_soma_o_filtro_sem_limite(self):
        d = self.credito.calcular()
        self.assertEqual((d["clientes"], d["credito"]), ([], None))
        self.assertEqual((d["cartoes"]["valor"], d["cartoes"]["quantidade"]), (7210.0, 9))
        self.assertEqual(d["cartoes"]["inadimplencia"], 3150.0)  # a 2ª parcela do 103 (650) + o 201 (2.500)

    def test_permitidos_do_assistente(self):
        d = self.credito.calcular([1], permitidos={BA})
        self.assertEqual(d["cartoes"]["valor"], 200.0)
        self.assertEqual(d["clientes"][0]["restante"], 3850.0)  # o limite é do cliente inteiro
        self.assertEqual([v["id"] for v in d["opcoes"]["vendedores"]], [BA])
        d = self.credito.calcular(permitidos=set())  # sem vendedores no acesso: nenhum título
        self.assertEqual((d["cartoes"]["quantidade"], d["cartoes"]["ticket"], d["titulos"]["linhas"]), (0, None, []))
        with self.assertRaises(PermissionError):  # nem cliente
            self.credito.calcular([1], permitidos=set())

    def test_cliente_fora_do_acesso(self):
        """O cliente é do acesso se é da carteira de um dos vendedores ou tem título de um deles (o 1 é da carteira
        do ES e tem o título 104 da BA)."""
        self.assertEqual([c for c in (1, 2, 3, 4, 7) if self.credito.no_acesso(c, {BA})], [1, 2, 7])
        self.assertTrue(self.credito.no_acesso(3, None))
        with self.assertRaises(PermissionError):
            self.credito.calcular([2, 3], permitidos={BA})
        with self.assertRaises(PermissionError):
            self.credito.analisar(3, 1000, permitidos={BA})
        self.assertEqual(self.credito.analisar(2, 1000, permitidos={BA})["cliente"]["id"], 2)
        with self.assertRaises(PermissionError):
            self.credito.conferir_cliente("3", {BA})
        self.credito.conferir_cliente("2", {BA})
        self.credito.conferir_cliente("3", None)
        self.credito.conferir_cliente("abc", {BA})  # código inválido: quem trata o pedido responde


class TestTitulos(Base):
    def test_dias_situacao_e_pago_de_cada_parcela(self):
        linhas = {t["id"]: t for t in self.credito.calcular([1])["titulos"]["linhas"]}
        # cada parcela pelo vencimento dela: o 102 pagou a 1ª com 1 dia e a 2ª com 8; o 103 pagou a 1ª no dia e deve a
        # 2ª há 8 dias
        esperado = {101: [(1, 1, "quitado")], 102: [(1, 1, "quitado"), (2, 8, "quitado_atraso")],
                    103: [(1, 0, "quitado"), (2, 8, "inadimplente")], 104: [(1, 7, "vencido")],
                    105: [(1, -25, "a_vencer")], 106: [(1, 7, "quitado")]}
        self.assertEqual({i: [(p["numero"], p["dias_atraso"], p["situacao"]) for p in t["itens"]]
                          for i, t in linhas.items()}, esperado)
        self.assertEqual((linhas[104]["vendedor"], linhas[103]["nota"], linhas[103]["prazo"]), ("Thais", "000103", "28 DIAS"))
        # o boleto: o valor total, o já pago (soma das parcelas), o que falta e quantas parcelas pagas
        pago = {i: (t["valor"], t["pago"], t["saldo"], t["pagas"], t["parcelas"]) for i, t in linhas.items()}
        self.assertEqual(pago, {101: (1000.0, 1000.0, 0.0, 1, 1), 102: (500.0, 500.0, 0.0, 2, 2),
                                103: (1300.0, 650.0, 650.0, 1, 2), 104: (200.0, 0.0, 200.0, 0, 1),
                                105: (400.0, 100.0, 300.0, 0, 1), 106: (600.0, 600.0, 0.0, 1, 1)})
        # cada parcela: o valor, o já pago (a paga em parte, o que entrou) e o que falta
        parcelas = {(i, p["numero"]): (p["valor"], p["pago"], p["saldo"], p["quitacao"])
                    for i, t in linhas.items() for p in t["itens"]}
        self.assertEqual(parcelas[(103, 1)], (650.0, 650.0, 0.0, D(2026, 9, 16)))
        self.assertEqual(parcelas[(103, 2)], (650.0, 0.0, 650.0, None))
        self.assertEqual(parcelas[(105, 1)], (400.0, 100.0, 300.0, None))

    def test_ordem_padrao_e_limite_de_linhas(self):
        d = self.credito.calcular([1])
        self.assertEqual([t["id"] for t in d["titulos"]["linhas"]], [105, 104, 103, 102, 101, 106])
        self.assertEqual(d["ordem"], {"coluna": "emissao", "sentido": "desc"})
        self.assertEqual((d["titulos"]["total"], d["titulos"]["parcelas"]), (6, 8))  # o 102 e o 103 em 2 parcelas
        with mock.patch.object(modulo, "MAX_TITULOS", 2):
            t = self.credito.calcular()["titulos"]
        self.assertEqual((t["total"], t["parcelas"], t["mostrando"], t["linhas"][0]["id"]), (9, 11, 2, 402))  # a data errada vem antes

    def test_ordenar_por_qualquer_coluna(self):
        # valor e já pago: os do boleto inteiro
        self.assertEqual(self.ids(clientes=[1], ordem="valor", sentido="desc"), [103, 101, 106, 102, 105, 104])
        self.assertEqual(self.ids(clientes=[1], ordem="valor", sentido="asc"), [104, 105, 102, 106, 101, 103])
        self.assertEqual(self.ids(clientes=[1], ordem="pago", sentido="desc"), [101, 103, 106, 102, 105, 104])
        # situação, atraso e quitação: os da parcela, e o boleto vem onde cai a primeira parcela dele. Da pior para a
        # melhor: a 2ª do 103 (inadimplente), a do 104 (vencido), a 2ª do 102 (quitado com atraso), a do 105 (a vencer);
        # os quitados em dia (101 e 106) pela emissão mais recente
        self.assertEqual(self.ids(clientes=[1], ordem="situacao", sentido="desc"), [103, 104, 102, 105, 101, 106])
        # o 103 sobe para 2º: a 1ª parcela dele foi paga no dia (0); o 102 vem pela 1ª (1 dia), antes do 101 (emissão)
        self.assertEqual(self.ids(clientes=[1], ordem="dias", sentido="asc"), [105, 103, 102, 101, 104, 106])
        self.assertEqual(self.ids(clientes=[1], ordem="dias", sentido="desc"), [103, 102, 104, 106, 101, 105])
        self.assertEqual(self.ids(clientes=[1], ordem="quitacao", sentido="asc"), [106, 101, 102, 103, 105, 104])  # vazias no fim
        # as parcelas de um boleto nunca se separam e vêm na ordem do número
        d = self.credito.calcular([1], ordem="dias", sentido="desc")
        self.assertEqual([p["numero"] for p in d["titulos"]["linhas"][0]["itens"]], [1, 2])
        self.assertEqual(self.ids(ordem="vendedor", sentido="asc")[:2], [402, 401])  # Edir, pelo nome mostrado
        self.assertEqual(self.ids(ordem="titulo", sentido="asc")[0], 101)
        d = self.credito.calcular(ordem="cliente", sentido="desc")
        self.assertEqual(d["titulos"]["linhas"][0]["cliente"], "PADARIA DA MARIA")
        self.assertEqual(d["ordem"], {"coluna": "cliente", "sentido": "desc"})
        with mock.patch.object(modulo, "MAX_TITULOS", 1):  # a ordem vale para o filtro inteiro, antes de cortar
            self.assertEqual(self.ids(ordem="valor", sentido="desc"), [201])

    def test_ordem_em_niveis(self):
        # o primeiro manda e os outros desempatam: Rubens (101, 102, 103, 105, 106) e Thais (104), pelo nome mostrado;
        # dentro de cada vendedor, o maior valor primeiro (só pelo vendedor, o desempate seria a emissão)
        self.assertEqual(self.ids(clientes=[1], ordem="vendedor", sentido="asc"), [105, 103, 102, 101, 106, 104])
        self.assertEqual(self.ids(clientes=[1], ordem="vendedor,valor", sentido="asc,desc"), [103, 101, 106, 102, 105, 104])
        # da pior situação para a melhor; os dois quitados (101 e 106) pelo menor valor, não mais pela emissão
        self.assertEqual(self.ids(clientes=[1], ordem="situacao,valor", sentido="desc,asc"), [103, 104, 102, 105, 106, 101])
        d = self.credito.calcular([1], ordem="vendedor,situacao,valor", sentido="desc,desc,desc")
        self.assertEqual([t["id"] for t in d["titulos"]["linhas"]], [104, 103, 102, 105, 101, 106])
        self.assertEqual(d["ordem"], {"coluna": "vendedor", "sentido": "desc"})
        self.assertEqual(d["ordens"], [{"coluna": "vendedor", "sentido": "desc"}, {"coluna": "situacao", "sentido": "desc"},
                                       {"coluna": "valor", "sentido": "desc"}])
        self.assertEqual(self.credito.calcular([1])["ordens"], [{"coluna": "emissao", "sentido": "desc"}])
        self.assertEqual(modulo.niveis_da_ordem("valor", None), [("valor", "asc")])  # sem sentido: crescente, como antes

    def test_opcoes(self):
        op = self.credito.calcular()["opcoes"]
        self.assertEqual([v["nome"] for v in op["vendedores"]], ["Edir", "Rubens", "Thais"])
        self.assertEqual(op["anos"], [2026, 2025])  # o ano 7190 (data errada) não vira opção

    def test_parametros_invalidos(self):
        for args in ({"mes": 13}, {"mes": 0}, {"ano": 7190}, {"clientes": [999]}, {"clientes": [1, 999]},
                     {"ordem": "nome; DROP"}, {"ordem": "valor", "sentido": "lado"},
                     {"ordem": "valor,valor", "sentido": "desc,asc"}, {"ordem": "valor,cliente", "sentido": "desc"},
                     {"ordem": "valor", "sentido": "desc,asc"}, {"ordem": "valor,", "sentido": "desc,asc"},
                     {"ordem": "valor,cliente,dias,pago", "sentido": "desc,asc,desc,desc"},
                     {"ordem": "valor,cliente", "sentido": "desc,lado"},
                     {"clientes": list(range(1, modulo.MAX_CLIENTES + 2))}):
            with self.assertRaises(ValueError, msg=args):
                self.credito.calcular(**args)


class TestParecer(Base):
    """O parecer de um limite novo (Credito.analisar). Hoje = 01/10/2026; a janela de 12 meses começa em 02/10/2025."""

    def inserir(self, titulos=(), clientes=(), limites=()):
        """Mais linhas no cache do teste (aberto só para leitura): fecha, grava e abre de novo."""
        cache = self.calc.cache
        cache._con.close()
        con = duckdb.connect(str(cache.arquivo))
        for tabela, linhas in (("titulos_receber", titulos), ("clientes", clientes), ("clientes_credito", limites)):
            if linhas:
                con.executemany(f"INSERT INTO {tabela} VALUES ({','.join('?' * len(linhas[0]))})", linhas)
        con.close()
        cache._abrir()

    def emporio(self, atrasados: int = 0, ultimo_mes: int = 9, limite: float = 3000.0):
        """Cliente 50, desde 2024, com 2 títulos de R$ 1.000 por mês na janela (dias 5 e 12, de nov/2025 até o
        ultimo_mes de 2026, ou até set/2026), a 14 dias, pagos no vencimento. Os dois se cruzam uma semana: o maior
        saldo em aberto é R$ 2.000. atrasados: quantos dos últimos foram pagos 10 dias depois do vencimento."""
        meses = [(2025, 11), (2025, 12)] + [(2026, m) for m in range(1, ultimo_mes + 1)]
        titulos = [(5000, 50, ES, D(2024, 1, 5), D(2024, 1, 19), D(2024, 1, 19), 1, 800.0)]  # fora da janela
        for n, (a, m) in enumerate((a, m) for a, m in meses for _ in (0, 1)):
            emissao = D(a, m, 5 if n % 2 == 0 else 12)
            vencimento = emissao + dt.timedelta(days=14)
            atraso = 10 if n >= 2 * len(meses) - atrasados else 0
            titulos.append((5001 + n, 50, ES, emissao, vencimento, vencimento + dt.timedelta(days=atraso), 1, 1000.0))
        self.inserir(titulos, [(50, "EMPORIO BOM", ES)], [(50, limite, "14 DIAS")])
        return len(titulos) - 1  # títulos na janela

    def status(self, a) -> dict:
        return {c["chave"]: c["status"] for c in a["criterios"]}

    def test_indicado(self):
        n = self.emporio()
        a = self.credito.analisar(50, 4000)  # 2x o maior saldo: ainda passa
        self.assertEqual(a["parecer"], "indicado")
        self.assertEqual(set(self.status(a).values()), {"ok"})
        self.assertEqual([c["chave"] for c in a["criterios"]], list(modulo.CRITERIOS))
        x = a["numeros"]
        self.assertEqual((x["maior_saldo"], x["maior_saldo_em"], x["pedido_vezes_maior_saldo"]),
                         (2000.0, D(2026, 9, 12), 2.0))  # empate: o dia mais recente
        self.assertEqual((x["quitados"], x["quitados_pontuais"], x["pontualidade"], x["atraso_medio"]), (n, n, 1.0, None))
        self.assertEqual((x["primeiro_titulo"], x["ultimo_titulo"], x["meses_cliente"]),
                         (D(2024, 1, 5), D(2026, 9, 12), 32))
        self.assertAlmostEqual(x["compras_mes"], n * 1000 / 12)
        self.assertEqual((x["prazo_real"], x["em_aberto"], x["limite_atual"]), (14, 0.0, 3000.0))
        self.assertEqual((a["limite_sugerido"], a["pedido"], a["hoje"]), (4000, 4000.0, D(2026, 10, 1)))
        self.assertEqual(a["cliente"], {"id": 50, "nome": "EMPORIO BOM", "carteira": "Rubens", "prazo": "14 DIAS",
                                        "bloqueio": {"bloqueado": False, "data": None, "observacao": None}})
        self.assertEqual((a["avisos"], a["regra"]), ([], modulo.REGRA))
        self.assertIn("2 anos e 8 meses", a["criterios"][2]["detalhe"])

    def test_limite_pedido_contra_o_maior_saldo(self):
        self.emporio()
        a = self.credito.analisar(50, 5000)  # 2,5x
        self.assertEqual((a["parecer"], self.status(a)["folga"]), ("ressalvas", "atencao"))
        self.assertIn("2,5 vezes o maior saldo em aberto", a["criterios"][3]["detalhe"])
        self.assertIn("R$ 2.000,00 em 12/09/2026", a["criterios"][3]["detalhe"])
        a = self.credito.analisar(50, 6000.01)  # acima de 3x: não indicado, mas o sugerido aparece
        self.assertEqual((a["parecer"], self.status(a)["folga"], a["limite_sugerido"]), ("nao_indicado", "bloqueio", 4000))
        a = self.credito.analisar(50, 3000)  # o mesmo de hoje: não é aumento
        self.assertEqual((a["parecer"], a["criterios"][3]["detalhe"]),
                         ("indicado", "Não é aumento: o limite de hoje é R$ 3.000,00."))

    def test_maior_saldo_conta_o_que_vinha_de_antes_da_janela(self):
        self.emporio()
        # emitido antes da janela e pago só em dezembro: no 1º dia dela (02/10/2025) o saldo já era R$ 9.000
        self.inserir([(5900, 50, ES, D(2025, 9, 1), D(2025, 9, 15), D(2025, 12, 1), 1, 9000.0)])
        x = self.credito.analisar(50, 4000)["numeros"]
        self.assertEqual((x["maior_saldo"], x["maior_saldo_em"]), (11000.0, D(2025, 11, 12)))

    def test_pontualidade_media(self):
        n = self.emporio(atrasados=3)
        a = self.credito.analisar(50, 4000)
        self.assertEqual((a["parecer"], self.status(a)["pontualidade"]), ("ressalvas", "atencao"))
        self.assertEqual((a["numeros"]["quitados_pontuais"], a["numeros"]["atraso_medio"]), (n - 3, 10))
        self.assertIn(f"({n - 3} de {n}); os atrasados foram pagos, em média, 10 dias", a["criterios"][1]["detalhe"])

    def test_pontualidade_baixa_tira_o_sugerido(self):
        self.emporio(atrasados=7)  # 15 de 22: abaixo de 70%
        a = self.credito.analisar(50, 4000)
        self.assertEqual((a["parecer"], self.status(a)["pontualidade"], a["limite_sugerido"]),
                         ("nao_indicado", "bloqueio", None))

    def test_sem_compra_recente_e_vencido_ha_poucos_dias(self):
        self.emporio(ultimo_mes=5)  # última compra em 12/05/2026
        self.inserir([(5950, 50, BA, D(2026, 5, 20), D(2026, 9, 27), None, 0, 300.0)])  # vencido há 4 dias
        a = self.credito.analisar(50, 4000)
        s = self.status(a)
        self.assertEqual((a["parecer"], s["recente"], s["inadimplencia"]), ("ressalvas", "atencao", "atencao"))
        self.assertIn("Última compra em 20/05/2026, há 134 dias", a["criterios"][5]["detalhe"])
        self.assertEqual(a["criterios"][0]["detalhe"],
                         "1 título vencido há até 7 dias (R$ 300,00): ainda dentro da tolerância.")

    def test_cliente_inadimplente(self):
        a = self.credito.analisar(1, 6000)
        s = self.status(a)
        self.assertEqual(a["parecer"], "nao_indicado")
        self.assertEqual((s["inadimplencia"], s["pontualidade"], s["tempo"], s["folga"], s["em_aberto"], s["recente"]),
                         ("bloqueio", "atencao", "ok", "bloqueio", "ok", "ok"))
        self.assertEqual(a["criterios"][0]["detalhe"], "1 título em aberto vencido há mais de 7 dias: R$ 1.300,00.")
        self.assertEqual(a["criterios"][1]["detalhe"], "Só 2 títulos quitados: pouco para medir.")  # o 106 é de antes
        x = a["numeros"]
        # 28/09: 103, 104 e 105 em aberto (o vencido e o inadimplente pelo valor do título)
        self.assertEqual((x["maior_saldo"], x["maior_saldo_em"], x["em_aberto"]), (1900.0, D(2026, 9, 28), 1150.0))
        self.assertEqual((x["inadimplencia"], x["titulos_inadimplentes"], a["limite_sugerido"]), (1300.0, 1, None))
        self.assertEqual(self.credito.analisar(1, 5000)["criterios"][3]["status"], "ok")  # o mesmo limite de hoje

    def test_ja_deve_mais_que_o_pedido(self):
        a = self.credito.analisar(2, 2000)  # deve 2.500 com limite de 2.000
        self.assertEqual(self.status(a)["em_aberto"], "atencao")
        self.assertIn("R$ 2.500,00, mais que o limite pedido", a["criterios"][4]["detalhe"])

    def test_sem_historico(self):
        a = self.credito.analisar(3, 2000)  # nenhum título
        s = self.status(a)
        self.assertEqual((a["parecer"], s["tempo"], s["folga"], s["recente"], s["pontualidade"]),
                         ("nao_indicado", "atencao", "bloqueio", "atencao", "atencao"))
        self.assertEqual((a["numeros"]["maior_saldo"], a["numeros"]["pedido_vezes_maior_saldo"], a["limite_sugerido"]),
                         (0.0, None, None))
        self.assertEqual(self.credito.analisar(3, 500)["parecer"], "ressalvas")  # abaixo do limite de hoje

    def test_data_digitada_errada_fica_fora(self):
        a = self.credito.analisar(4, 1000)  # o 402 (ano 7190) não é o primeiro nem o último título
        x = a["numeros"]
        self.assertEqual((x["primeiro_titulo"], x["ultimo_titulo"], x["meses_cliente"], x["quitados"]),
                         (D(2026, 9, 5), D(2026, 9, 5), 0, 1))
        self.assertIn("há menos de um mês: cliente novo", a["criterios"][2]["detalhe"])
        self.assertEqual((x["maior_saldo"], a["limite_sugerido"], a["parecer"]), (700.0, 1500, "ressalvas"))
        # o teto de 2x é arredondado para cima (1.400 -> 1.500): o sugerido sempre passa, mesmo acima de 2x
        a = self.credito.analisar(4, 1500)
        self.assertEqual((self.status(a)["folga"], a["numeros"]["pedido_vezes_maior_saldo"] > 2), ("ok", True))
        self.assertIn("o histórico sustenta até R$ 1.500,00", a["criterios"][3]["detalhe"])
        self.assertEqual(self.status(self.credito.analisar(4, 1500.01))["folga"], "atencao")

    def test_parametros_invalidos(self):
        for cliente, limite in ((1, 0), (1, -10), (1, "abc"), (1, "nan"), (1, "inf"), (1, None), (999, 1000),
                                ("x", 1000), (None, 1000)):
            with self.assertRaises(ValueError, msg=(cliente, limite)):
                self.credito.analisar(cliente, limite)
        self.assertEqual(self.credito.analisar("1", "6000.5")["pedido"], 6000.5)  # do endereço da página

    def test_a_pagina_leva_a_regra(self):
        self.assertEqual(self.credito.calcular([1])["regra_parecer"], modulo.REGRA)


class TestPrazos(Base):
    def test_dias_do_prazo(self):
        casos = {"A VISTA": [0], "01 DIA": [1], "7 DIAS": [7], "07 DIAS": [7], "28,35 DIAS": [28, 35],
                 "14, 21 E 28 DIAS": [14, 21, 28], "01, 30, 60 DIAS": [1, 30, 60], "": None, None: None, "BOLETO": None}
        self.assertEqual({k: modulo.dias_prazo(k) for k in casos}, casos)

    def test_lista_na_ordem_dos_dias(self):
        self.assertEqual(self.credito.prazos(), ["A VISTA", "07 DIAS", "28 DIAS"])  # sem os clientes sem prazo
        self.assertEqual(self.credito.cadastro(1), {"id": 1, "nome": "MERCADO DO JOAO", "limite": 5000.0,
                                                    "prazo": "28 DIAS"})
        self.assertEqual(self.credito.cadastro(4)["prazo"], None)
        with self.assertRaises(ValueError):
            self.credito.cadastro(999)


class TestRetrato(Base):
    """O retrato que a reanálise grava (Credito.retrato). Hoje = 01/10/2026; os 12 meses vão de 02/10/2025 até hoje e os
    3 meses, de 04/07/2026."""

    def test_cliente_com_historico(self):
        r = self.credito.retrato(1, 6000, 5000)
        self.assertEqual((r["versao"], r["cliente"], r["dados_ate"], r["hoje"], r["sem_parcelas"]),
                         (1, {"id": 1, "nome": "MERCADO DO JOAO"}, "2026-10-01T08:00:00", "2026-10-01", False))
        self.assertEqual(r["cadastro"], {
            "limite": 5000.0, "prazo": "28 DIAS", "prazo_dias": [28], "id_vendedor_carteira": ES, "carteira": "Rubens",
            "cidade": "VILA VELHA", "uf": "ES", "area": "ROTA 1", "segmento": "MERCADO", "rede": "SEMANAL",
            "inativo": False, "data_cadastro": "2020-01-01", "meses_cadastro": 81, "bloqueado_no_erp": False,
            "data_do_bloqueio_no_erp": None, "observacao_do_bloqueio_no_erp": None})
        # os cartões da página: os 6 títulos, o 106 de 2025 também
        self.assertEqual(r["historico"], {
            "compras_valor": 4000.0, "compras_qtd": 6, "ticket_medio": 666.67, "quitados": 3, "quitados_com_atraso": 1,
            "pontualidade": 0.6667, "inadimplencia": 1300.0, "primeiro_titulo": "2025-09-05",
            "ultimo_titulo": "2026-09-28", "meses_cliente": 12, "dias_sem_compra": 3})
        # em aberto: 103 (inadimplente, 8 dias), 104 (vencido há 7) e 105 (a vencer), menos as parcelas pagas
        self.assertEqual(r["aberto_hoje"], {
            "titulos": 3, "valor_dos_titulos": 1900.0, "pago_em_parcelas": 750.0, "em_aberto": 1150.0,
            "limite_restante": 3850.0, "uso_do_limite": 0.23, "a_vencer": 400.0, "vencidos_ate_7_dias": 1,
            "vencidos_ate_7_dias_valor": 200.0, "inadimplentes": 1, "inadimplencia": 1300.0, "maior_atraso_dias": 8})
        # 12 meses: 101 a 105; quitados 101 (1 dia) e 102 (8 dias); atraso ponderado (1.000×1 + 500×8) ÷ 1.500
        self.assertEqual(r["ultimos_12_meses"], {
            "titulos": 5, "compras_valor": 3400.0, "compras_mes": 283.33, "ticket_medio": 680.0, "meses_com_compra": 2,
            "quitados": 2, "quitados_pontuais": 1, "pontualidade": 0.5, "atraso_medio_dos_atrasados": 8.0,
            "atraso_ponderado_dias": 3.3, "maior_atraso_dias": 8, "atraso_grave_dias": 30,
            "quitados_com_atraso_grave": 0, "prazo_real_dias": 28.0, "maior_saldo": 1900.0,
            "maior_saldo_em": "2026-09-28"})
        self.assertEqual(r["ultimos_3_meses"], {"dias": 90, "compras_valor": 3400.0, "quitados": 2,
                                                "quitados_pontuais": 1, "pontualidade": 0.5})
        # os 12 meses completos antes de outubro: só agosto e setembro têm títulos
        self.assertEqual([m["mes"] for m in r["mes_a_mes"]][::11], ["2025-10", "2026-09"])
        meses = {m["mes"]: m for m in r["mes_a_mes"] if m["titulos"]}
        self.assertEqual(meses, {
            "2026-08": {"mes": "2026-08", "compras_valor": 1500.0, "titulos": 2, "quitados": 2, "quitados_com_atraso": 1},
            "2026-09": {"mes": "2026-09", "compras_valor": 1900.0, "titulos": 3, "quitados": 0, "quitados_com_atraso": 0}})
        # vendas do cadastro de clientes (as duas de 02/09) e as devoluções não canceladas (100 + 50)
        self.assertEqual(r["vendas_12_meses"], {"venda_bruta": 1300.0, "devolucoes": 150.0, "taxa_devolucao": 0.1154,
                                                "dias_com_venda": 1, "produtos": 2})
        p = r["parecer"]
        self.assertEqual(p["regra"], modulo.REGRA)
        pagina = self.credito.analisar(1, 6000)
        self.assertEqual((p["pedido"]["valor"], p["pedido"]["parecer"], p["pedido"]["limite_sugerido"]),
                         (6000.0, pagina["parecer"], None))
        self.assertEqual([c["detalhe"] for c in p["pedido"]["criterios"]], [c["detalhe"] for c in pagina["criterios"]])
        self.assertEqual(p["pedido"]["vezes_maior_saldo"], 3.158)
        # o liberado é o limite de hoje: não é aumento, mas a inadimplência continua bloqueando
        self.assertEqual((p["liberado"]["parecer"], p["liberado"]["criterios"][3]["status"]), ("nao_indicado", "ok"))
        self.assertEqual(json.loads(json.dumps(r)), r)  # vai para o banco como JSON

    def test_liberado_zero_e_cliente_sem_titulos(self):
        r = self.credito.retrato(7, 1000, 0)  # código 7: só uma venda de funcionário com o mesmo código
        self.assertIsNone(r["parecer"]["liberado"])
        self.assertEqual((r["historico"]["compras_qtd"], r["historico"]["primeiro_titulo"], r["historico"]["dias_sem_compra"]),
                         (0, None, None))
        self.assertEqual((r["vendas_12_meses"]["venda_bruta"], r["vendas_12_meses"]["taxa_devolucao"]), (0.0, None))
        self.assertEqual((r["ultimos_12_meses"]["pontualidade"], r["ultimos_12_meses"]["maior_saldo_em"]), (None, None))
        self.assertEqual(r["cadastro"]["prazo_dias"], None)
        self.assertEqual(r["parecer"]["pedido"]["parecer"], "nao_indicado")  # sem nada em aberto em 12 meses
        with self.assertRaises(ValueError):
            self.credito.retrato(999, 1000, 1000)

    def test_data_digitada_errada_fica_fora_do_mes_a_mes(self):
        r = self.credito.retrato(4, 1000, 1000)
        self.assertEqual({m["mes"]: m["compras_valor"] for m in r["mes_a_mes"] if m["titulos"]}, {"2026-09": 700.0})
        self.assertEqual(r["ultimos_12_meses"]["maior_atraso_dias"], -5)  # pago antes do vencimento

    def test_perfil_igual_ao_do_retrato(self):
        r = self.credito.retrato(1, 6000, 6000)
        hoje = self.credito.perfil(1, 6000)
        self.assertEqual(hoje["cliente"], {"id": 1, "nome": "MERCADO DO JOAO"})
        gravado = modulo.perfil_do_retrato(r)
        self.assertEqual(set(gravado), set(hoje) - {"cliente"})
        for k, v in gravado.items():
            self.assertAlmostEqual(v, hoje[k], places=2, msg=k)
        self.assertIsNone(self.credito.perfil(3)["pedido_vezes_maior_saldo"])  # sem saldo nenhum

    def test_depois_de_uma_reanalise(self):
        d = self.credito.depois([(1, D(2026, 8, 15), 5000.0), (1, D(2026, 10, 1), 5000.0), (3, D(2026, 9, 1), 0.0)])
        # depois de 15/08: 103, 104 e 105; venceu há mais de 7 dias só o 103, que não foi pago
        self.assertEqual(d[0], {
            "dias_desde": 47, "titulos_emitidos": 3, "valor_emitido": 1900.0, "vencidos_ha_mais_de_7_dias": 1,
            "pagos_em_dia": 0, "pontualidade": 0.0, "titulos_inadimplentes_hoje": 1, "inadimplencia_hoje": 1300.0,
            "maior_saldo": 1900.0, "maior_saldo_em": "2026-09-28", "uso_maximo_do_liberado": 0.38,
            "limite_no_cadastro_hoje": 5000.0, "prazo_no_cadastro_hoje": "28 DIAS"})
        self.assertEqual((d[1]["dias_desde"], d[1]["titulos_emitidos"], d[1]["maior_saldo_em"],
                          d[1]["uso_maximo_do_liberado"]), (0, 0, None, None))  # registrada no dia dos dados
        self.assertEqual((d[2]["titulos_emitidos"], d[2]["pontualidade"], d[2]["uso_maximo_do_liberado"],
                          d[2]["limite_no_cadastro_hoje"]), (0, None, None, 1000.0))
        self.assertEqual(self.credito.depois([]), [])


class TestBusca(Base):
    def test_busca_por_nome(self):
        self.assertEqual([c["id"] for c in self.credito.buscar("merc")], [1, 4])
        self.assertEqual([c["id"] for c in self.credito.buscar("Açougue")], [3])  # sem acento nem caixa
        self.assertEqual([c["id"] for c in self.credito.buscar("o")], [1, 4, 3])  # quem tem títulos antes
        self.assertEqual(self.credito.buscar("  "), [])
        c = self.credito.buscar("joao")[0]
        self.assertEqual((c["nome"], c["carteira"], c["titulos"]), ("MERCADO DO JOAO", "Rubens", 6))

    def test_busca_pela_razao_social(self):
        self.assertEqual([c["id"] for c in self.credito.buscar("paes")], [2])  # o nome é PADARIA DA MARIA
        self.assertEqual([c["id"] for c in self.credito.buscar("Carnes")], [3])
        c = self.credito.buscar("paes")[0]
        self.assertEqual((c["nome"], c["razao_social"], c["cnpj"]), ("PADARIA DA MARIA", "MARIA PAES LTDA",
                                                                     "22.333.444/0001-55"))
        self.assertEqual(self.credito.buscar("merceari")[0]["razao_social"], None)  # o 4 não tem detalhe

    def test_busca_pelo_cnpj(self):
        self.assertEqual([c["id"] for c in self.credito.buscar("11.222.333/0001-81")], [1])
        self.assertEqual([c["id"] for c in self.credito.buscar("11222333")], [1])  # a raiz acha as filiais
        self.assertEqual([c["id"] for c in self.credito.buscar(" 22.333 ")], [2])
        self.assertEqual(self.credito.buscar("22"), [])  # menos de MIN_CNPJ dígitos: não procura no CNPJ
        self.assertEqual(self.credito.buscar("333444"), [])  # só o começo do CNPJ

    def test_codigo_nao_busca(self):
        self.assertEqual(self.credito.buscar("4"), [])
        self.assertEqual(self.credito.buscar("2"), [])

    def test_cliente_da_busca_pelo_codigo(self):
        c, = self.credito.cliente_da_busca(2)
        self.assertEqual((c["id"], c["nome"], c["cnpj"], c["carteira"]), (2, "PADARIA DA MARIA", "22.333.444/0001-55",
                                                                         "Thais"))
        self.assertEqual([c["id"] for c in self.credito.cliente_da_busca("4")], [4])
        self.assertEqual(self.credito.cliente_da_busca(99), [])
        self.assertEqual(self.credito.cliente_da_busca(2, permitidos={ES}), [])  # fora do acesso
        with self.assertRaises(ValueError):
            self.credito.cliente_da_busca("x")

    def test_sem_o_detalhe_no_cache(self):
        self.calc.cache.sem_detalhe = True
        self.assertEqual(self.credito.buscar("paes"), [])
        self.assertEqual([(c["id"], c["razao_social"]) for c in self.credito.buscar("maria")], [(2, None)])

    def test_busca_so_os_clientes_do_acesso(self):
        self.assertEqual([c["id"] for c in self.credito.buscar("merc", permitidos={BA})], [1])  # o título 104
        self.assertEqual([c["id"] for c in self.credito.buscar("merc", permitidos={EDIR})], [4])
        self.assertEqual([c["id"] for c in self.credito.buscar("o", permitidos={ES})], [1, 3])
        self.assertEqual(self.credito.buscar("sao jose carnes", permitidos={BA}), [])  # a razão social também
        self.assertEqual(self.credito.buscar("22333", permitidos={ES}), [])  # e o CNPJ
        self.assertEqual(self.credito.buscar("merc", permitidos=set()), [])
        self.assertEqual([c["id"] for c in self.credito.buscar("merc", permitidos=None)], [1, 4])


class TestBuscaSemCnpj(Base):
    cnpj_no_cache = False

    def test_busca_pelo_nome_e_pela_razao_social(self):
        self.assertTrue(self.calc.cache.sem_cnpj)
        self.assertEqual(self.credito.buscar("11222333"), [])
        self.assertEqual([(c["id"], c["cnpj"]) for c in self.credito.buscar("paes")], [(2, None)])


class TestBloqueio(Base):
    """O bloqueio no cadastro do ERP (BLOQUEIOS de tests/apoio.py): a padaria (2) bloqueada desde 20/09/2026; o açougue (3)
    desbloqueado, com a observação antiga. Só aparece: o parecer continua pelos números."""

    BLOQUEADA = {"bloqueado": True, "data": D(2026, 9, 20), "observacao": "BLOQUEADO POR PERDA DE RECEBIMENTO DA NF 640001."}

    def test_na_pagina(self):
        d = self.credito.calcular([2])
        self.assertEqual(d["clientes"][0]["bloqueio"], self.BLOQUEADA)
        self.assertEqual((d["credito"]["bloqueados"], d["avisos"]), (1, []))
        self.assertEqual(self.credito.calcular([3])["clientes"][0]["bloqueio"],
                         {"bloqueado": False, "data": D(2024, 4, 19),
                          "observacao": "VENDA SOMENTE A VISTA.\nAUTORIZADO PELO FINANCEIRO."})
        self.assertEqual(self.credito.calcular([1])["clientes"][0]["bloqueio"],
                         {"bloqueado": False, "data": None, "observacao": None})
        d = self.credito.calcular([3, 2, 1])
        self.assertEqual((d["credito"]["bloqueados"], [c["bloqueio"]["bloqueado"] for c in d["clientes"]]),
                         (1, [False, True, False]))
        self.assertEqual({c["id"]: c["bloqueado"] for c in self.credito.buscar("a")}, {1: False, 2: True, 3: False, 4: False})

    def test_nao_muda_o_parecer(self):
        a = self.credito.analisar(2, 3000)
        self.assertEqual(a["cliente"]["bloqueio"], self.BLOQUEADA)
        outro = tempfile.TemporaryDirectory()
        self.addCleanup(outro.cleanup)
        calc = criar_calc(Path(outro.name), bloqueios=False)
        self.addCleanup(calc.cache._con.close)
        sem = Credito(calc.cache, lambda: dict(NOMES)).analisar(2, 3000)
        self.assertIsNone(sem["cliente"]["bloqueio"])
        tira = lambda x: {k: v for k, v in x.items() if k != "cliente"}  # noqa: E731
        self.assertEqual(tira(a), tira(sem))

    def test_no_retrato_da_reanalise(self):
        c = self.credito.retrato(2, 3000, 2000)["cadastro"]
        self.assertEqual((c["bloqueado_no_erp"], c["data_do_bloqueio_no_erp"], c["observacao_do_bloqueio_no_erp"]),
                         (True, "2026-09-20", self.BLOQUEADA["observacao"]))
        c = self.credito.retrato(3, 3000, 2000)["cadastro"]
        self.assertEqual((c["bloqueado_no_erp"], c["data_do_bloqueio_no_erp"]), (False, "2024-04-19"))

    def test_no_assistente(self):
        a = criar_assistente(self.pasta, self.calc)
        r = a.recorte(None, credito=True)
        self.assertEqual(r.cursor().execute("SELECT bloqueado_no_erp, data_bloqueio, observacao_bloqueio FROM clientes "
                                            "WHERE id_cliente = 2").fetchone(),
                         (True, D(2026, 9, 20), self.BLOQUEADA["observacao"]))
        self.assertEqual(r.cursor().execute("SELECT COUNT(*) FROM clientes WHERE bloqueado_no_erp").fetchone()[0], 1)
        colunas = {x[0] for x in a.recorte(None).cursor().execute("DESCRIBE clientes").fetchall()}
        self.assertFalse({"bloqueado_no_erp", "observacao_bloqueio"} & colunas)  # sem a página: nem existe
        f = Ferramentas(r, self.calc, a.cfg, None, credito=a.credito)
        res, p = f.executar("credito_cliente", {"id_cliente": 2})
        self.assertIsNone(p["erro"])
        self.assertEqual(res["cliente"]["bloqueio_no_erp"],
                         {"bloqueado": True, "data_no_erp": D(2026, 9, 20), "observacao": self.BLOQUEADA["observacao"]})


class TestSemBloqueio(Base):
    bloqueios_no_cache = False

    def test_avisa_e_nao_marca_ninguem(self):
        self.assertTrue(self.calc.cache.sem_bloqueio)
        d = self.credito.calcular([2, 1])
        self.assertEqual(([c["bloqueio"] for c in d["clientes"]], d["credito"]["bloqueados"]), ([None, None], None))
        self.assertEqual(len(d["avisos"]), 1)
        self.assertIn("ainda não chegou", d["avisos"][0])
        self.assertEqual(self.credito.calcular()["avisos"], [])  # sem cliente escolhido, nada a avisar
        self.calc.cache.info["bloqueio_erro"] = "Column unknown OBSBLOQUEADO"
        self.assertIn("Não deu para ler", self.credito.calcular([2])["avisos"][0])
        self.assertFalse(any(c["bloqueado"] for c in self.credito.buscar("a")))
        self.assertIsNone(self.credito.retrato(2, 3000, 2000)["cadastro"]["bloqueado_no_erp"])
        a = criar_assistente(self.pasta, self.calc)
        self.assertIsNone(a.recorte(None, credito=True).cursor().execute(
            "SELECT bloqueado_no_erp FROM clientes WHERE id_cliente = 2").fetchone()[0])


class TestSemParcelas(Base):
    """Sem o resumo das parcelas por título (titulos_parcelas), mas com as parcelas uma a uma: o limite conta tudo como
    não pago; a tabela continua parcela a parcela."""
    parcelas_no_cache = False

    def test_conta_tudo_como_nao_pago_e_avisa(self):
        d = self.credito.calcular([1])
        self.assertTrue(self.calc.cache.sem_parcelas)
        self.assertEqual((d["clientes"][0]["em_aberto"], d["clientes"][0]["restante"]), (1900.0, 3100.0))
        self.assertEqual(len(d["avisos"]), 1)
        self.assertIn("o limite já utilizado e o restante ainda não descontam", d["avisos"][0])
        pago = {t["id"]: (t["pago"], t["parcelas"]) for t in d["titulos"]["linhas"]}
        self.assertEqual((pago[102], pago[103], pago[105]), ((500.0, 2), (650.0, 2), (100.0, 1)))
        self.assertEqual(self.ids(clientes=[1], ordem="pago", sentido="desc")[:2], [101, 106])
        p = self.credito.analisar(1, 6000)
        self.assertEqual((p["numeros"]["em_aberto"], len(p["avisos"])), (1900.0, 1))
        a = criar_assistente(self.pasta, self.calc)
        saldo = a.recorte(None, credito=True).cursor().execute(
            "SELECT saldo FROM titulos_receber WHERE id_titulo = 103").fetchone()[0]
        self.assertEqual(saldo, 1300.0)


class TestPorTitulo(Base):
    """Sem as parcelas uma a uma no cache (o computador da empresa com o código anterior): a tabela e os cartões contam
    por título, pelo vencimento da última parcela, como antes, e a página avisa."""
    parcelas_uma_a_uma_no_cache = False

    def test_conta_por_titulo_e_avisa(self):
        d = self.credito.calcular([1])
        self.assertFalse(d["por_parcela"])
        k = d["cartoes"]
        self.assertEqual((k["unidade"], k["quitados"], k["quitados_atrasados"]), ("titulos", 3, 1))
        self.assertAlmostEqual(k["pontualidade"], 2 / 3)
        self.assertEqual(k["inadimplencia"], 650.0)  # o 103, pelo que falta dele (1.300 − a 1ª parcela paga)
        self.assertEqual(len(d["avisos"]), 1)
        self.assertIn("contam por título", d["avisos"][0])
        linhas = {t["id"]: t for t in d["titulos"]["linhas"]}
        self.assertEqual({i: [(p["dias_atraso"], p["situacao"]) for p in t["itens"]] for i, t in linhas.items()},
                         {101: [(1, "quitado")], 102: [(8, "quitado_atraso")], 103: [(8, "inadimplente")],
                          104: [(7, "vencido")], 105: [(-25, "a_vencer")], 106: [(7, "quitado")]})
        self.assertEqual((linhas[103]["pago"], linhas[103]["pagas"], linhas[103]["parcelas"], linhas[103]["nota"]),
                         (650.0, 1, 2, None))
        self.assertEqual(self.ids(clientes=[1], ordem="dias", sentido="asc"), [105, 101, 104, 106, 103, 102])
        self.assertEqual(self.ids(clientes=[1], ordem="titulo", sentido="asc"), [101, 102, 103, 104, 105, 106])
        a = criar_assistente(self.pasta, self.calc)
        res, p = Ferramentas(a.recorte(None, credito=True), self.calc, a.cfg, None, credito=a.credito).executar(
            "credito_cliente", {"id_cliente": 1})
        self.assertIsNone(p["erro"])
        abertos = {t["titulo"]: t for t in res["titulos_em_aberto"]}
        self.assertEqual(list(abertos), [105, 104, 103])
        self.assertEqual((abertos[103]["valor_ja_pago"], abertos[103]["parcelas_pagas"]), (650.0, "1 de 2"))
        self.assertIn("quitados", res["compras"])


class TestParcelaAtrasadaAntesDaUltima(Base):
    """O caso que mudou a conta: o açougue (3) tem um boleto de R$ 300 em 3 parcelas (7, 14 e 21 dias), nada pago, com a
    1ª vencida há 14 dias, a 2ª há 7 e a 3ª vencendo hoje (01/10). Pelo título (o vencimento da última parcela) ele é
    "a vencer"; parcela a parcela, a 1ª já é inadimplente."""
    titulos_extras = [(301, 3, ES, D(2026, 9, 10), D(2026, 10, 1), None, 0, 300.0)]
    parcelas_extras = [(301, 3, 0, 0.0)]
    linhas_parcelas = [*PARCELAS_UMA_A_UMA,
                       (3011, 301, 1, D(2026, 9, 17), D(2026, 9, 17), None, 0, 0, 100.0, 0.0, 0.0, 0.0),
                       (3012, 301, 2, D(2026, 9, 24), D(2026, 9, 24), None, 0, 0, 100.0, 0.0, 0.0, 0.0),
                       (3013, 301, 3, D(2026, 10, 1), D(2026, 10, 1), None, 0, 0, 100.0, 0.0, 0.0, 0.0)]

    def test_cada_parcela_pelo_vencimento_dela(self):
        d = self.credito.calcular([3])
        [b] = d["titulos"]["linhas"]
        self.assertEqual((b["valor"], b["pago"], b["parcelas"], b["pagas"]), (300.0, 0.0, 3, 0))
        self.assertEqual([(p["numero"], p["vencimento"], p["dias_atraso"], p["situacao"]) for p in b["itens"]],
                         [(1, D(2026, 9, 17), 14, "inadimplente"), (2, D(2026, 9, 24), 7, "vencido"),
                          (3, D(2026, 10, 1), 0, "a_vencer")])
        self.assertEqual(d["cartoes"]["inadimplencia"], 100.0)  # só a 1ª parcela
        self.assertEqual(d["clientes"][0]["em_aberto"], 300.0)  # o limite já utilizado é o boleto inteiro

    def test_o_parecer_continua_por_titulo(self):
        """Decisão do usuário (2026-12-09): o parecer de um limite novo não mudou. Para ele, o boleto vence só no último
        dia: nada vencido, e o retrato da reanálise guarda a inadimplência por título (0)."""
        a = self.credito.analisar(3, 1000)
        self.assertEqual(self.status(a)["inadimplencia"], "ok")
        self.assertEqual(self.credito.retrato(3, 1000, 1000)["historico"]["inadimplencia"], 0.0)

    def status(self, a) -> dict:
        return {c["chave"]: c["status"] for c in a["criterios"]}


class TestSemCredito(Base):
    credito_no_cache = False

    def test_cache_sem_as_tabelas(self):
        self.assertTrue(self.calc.cache.sem_credito)
        for conta in (lambda: self.credito.calcular([1]), lambda: self.credito.analisar(1, 6000)):
            with self.assertRaises(RuntimeError) as e:
                conta()
            self.assertIn("ainda não chegaram", str(e.exception))
        self.calc.cache.info["credito_erro"] = "Table unknown CONTASRECEBER"
        with self.assertRaises(RuntimeError) as e:
            self.credito.buscar("merc")
        self.assertIn("não deu para ler", str(e.exception))

    def test_assistente_com_credito_sem_os_dados(self):
        a = criar_assistente(self.pasta, self.calc)
        c = a.recorte(None, credito=True).cursor()
        self.assertEqual(c.execute("SELECT COUNT(*) FROM titulos_receber").fetchone()[0], 0)
        self.assertIsNone(c.execute("SELECT limite_credito FROM clientes WHERE id_cliente = 1").fetchone()[0])


class TestAssistente(Base):
    def test_sem_a_pagina_nao_existe(self):
        a = criar_assistente(self.pasta, self.calc)
        c = a.recorte(None).cursor()
        with self.assertRaises(duckdb.CatalogException):
            c.execute("SELECT * FROM titulos_receber")
        colunas = {r[0] for r in c.execute("DESCRIBE clientes").fetchall()}
        self.assertFalse({"limite_credito", "prazo"} & colunas)
        f = Ferramentas(a.recorte(None), self.calc, a.cfg, None)
        r, p = f.executar("credito_cliente", {"id_cliente": 1})
        self.assertIn("Reavaliação de Crédito", p["erro"])

    def test_com_a_pagina(self):
        a = criar_assistente(self.pasta, self.calc)
        r = a.recorte(None, credito=True)
        self.assertIsNot(r, a.recorte(None))  # recortes diferentes com e sem crédito
        c = r.cursor()
        self.assertEqual(c.execute("SELECT limite_credito, prazo FROM clientes WHERE id_cliente = 1").fetchone(),
                         (5000.0, "28 DIAS"))
        linhas = dict(c.execute("SELECT id_titulo, situacao FROM titulos_receber WHERE id_cliente = 1").fetchall())
        self.assertEqual(linhas, {101: "quitado", 102: "quitado com atraso", 103: "inadimplente", 104: "vencido",
                                  105: "a vencer", 106: "quitado"})
        self.assertEqual(c.execute("SELECT SUM(valor) FROM titulos_receber WHERE NOT quitado AND situacao = "
                                   "'inadimplente'").fetchone()[0], 3800.0)
        self.assertEqual(c.execute("SELECT parcelas, parcelas_pagas, valor_pago, saldo FROM titulos_receber "
                                   "WHERE id_titulo = 103").fetchone(), (2, 1, 650.0, 650.0))
        self.assertEqual(c.execute("SELECT SUM(saldo) FROM titulos_receber WHERE id_cliente = 1").fetchone()[0], 1150.0)
        f = Ferramentas(r, self.calc, a.cfg, None, credito=a.credito)
        res, p = f.executar("credito_cliente", {"id_cliente": 1, "mes": 9})
        self.assertIsNone(p["erro"])
        pagina = self.credito.calcular([1], mes=9)
        self.assertEqual(res["compras"]["valor"], pagina["cartoes"]["valor"])
        self.assertEqual(res["cliente"]["limite_restante"], pagina["clientes"][0]["restante"])
        self.assertEqual(res["cliente"]["ja_pago_em_parcelas"], 750.0)
        # parcela a parcela: só as em aberto, cada uma com o vencimento e o atraso dela; a do boleto dividido diz qual
        # é e o valor do boleto
        abertos = {(t["titulo"], t.get("parcela")): t for t in res["parcelas_em_aberto"]}
        self.assertEqual(list(abertos), [(105, None), (104, None), (103, "2 de 2")])
        x = abertos[(103, "2 de 2")]
        self.assertEqual((x["nota"], x["valor"], x["valor_ja_pago"], x["valor_do_boleto"], x["dias_atraso"], x["situacao"]),
                         ("000103", 650.0, 0.0, 1300.0, 8, "inadimplente"))
        self.assertNotIn("valor_do_boleto", abertos[(104, None)])
        self.assertEqual(len(res["parcelas_dos_ultimos_titulos"]), 5)  # os 4 títulos de setembro: o 103 em 2 parcelas
        self.assertEqual((res["compras"]["parcelas_quitadas"], res["compras"]["inadimplencia"]), (2, 650.0))
        self.assertIn("parcela a parcela", res["conta_do_atraso"])
        self.assertNotIn("parecer_novo_limite", res)

    def test_parecer_de_um_limite_novo(self):
        a = criar_assistente(self.pasta, self.calc)
        # acesso só da BA: o parecer é o da página, com o histórico inteiro do cliente
        f = Ferramentas(a.recorte(a.ids_do_escopo(None, {"BA"}), credito=True), self.calc, a.cfg, {"BA"},
                        credito=a.credito)
        res, p = f.executar("credito_cliente", {"id_cliente": 1, "novo_limite": 6000})
        self.assertIsNone(p["erro"])
        x, pagina = res["parecer_novo_limite"], self.credito.analisar(1, 6000)
        self.assertEqual((x["parecer"], x["limite_pedido"], x["limite_sugerido"]), ("Não indicado", 6000.0, None))
        self.assertEqual([c["detalhe"] for c in x["criterios"]], [c["detalhe"] for c in pagina["criterios"]])
        self.assertEqual((x["criterios"][0]["criterio"], x["criterios"][0]["resultado"]), ("Inadimplência", "bloqueio"))
        self.assertEqual(x["maior_saldo_em_aberto_12_meses"], 1900.0)
        _, p = f.executar("credito_cliente", {"id_cliente": 1, "novo_limite": -5})
        self.assertIn("maior que zero", p["erro"])

    def test_acesso_restrito_so_ve_os_titulos_dos_seus(self):
        a = criar_assistente(self.pasta, self.calc)
        ids = a.ids_do_escopo(None, {"BA"})
        r = a.recorte(ids, credito=True)
        vistos = {x[0] for x in r.cursor().execute("SELECT DISTINCT id_vendedor FROM titulos_receber").fetchall()}
        self.assertEqual(vistos, {BA})
        nomes = dict(r.cursor().execute("SELECT id_titulo, cliente FROM titulos_receber").fetchall())
        self.assertEqual(nomes[104], "MERCADO DO JOAO")  # cliente da carteira do ES, com título vendido pela BA
        f = Ferramentas(r, self.calc, a.cfg, {"BA"}, credito=a.credito)
        res, _ = f.executar("credito_cliente", {"id_cliente": 1})
        self.assertEqual((res["compras"]["valor"], res["cliente"]["limite_restante"]), (200.0, 3850.0))
        self.assertIn("aviso", res)

    def test_gestao_divide_o_recorte_com_credito(self):
        a = criar_assistente(self.pasta, self.calc)
        self.assertIs(a.recorte(None, credito=True), a.recorte(None, credito=True))
        self.assertIs(a._completo[1], a.recorte(None, credito=True))


if __name__ == "__main__":
    unittest.main()
