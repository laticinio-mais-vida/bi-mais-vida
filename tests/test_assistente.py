"""Assistente: recorte por acesso, ferramentas, travas do SQL e o laço com a API (cliente falso).

Rodar na raiz do projeto: python -m unittest discover -s tests
"""
from __future__ import annotations

import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from bi.assistente import ErroAssistente, Ferramentas
from bi.banco import BancoForaDoAr
from tests.apoio import (BA, EDIR, ES, USUARIO_ADMIN, USUARIO_VIS, ClienteFalso, ConversasFalsas, RegistroFalso,
                         bloco_ferramenta, bloco_pensamento, bloco_texto, criar_assistente, criar_calc, resposta)
from tests.test_arquivos import TEM_PDF, TEM_XLSX, ler_excel


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        self.calc = criar_calc(self.pasta, fora=(999,))

    def tearDown(self):
        self.calc.cache._con.close()
        self._tmp.cleanup()

    def ferramentas(self, ids=None, equipes=None, **ia):
        a = criar_assistente(self.pasta, self.calc, **ia)
        return Ferramentas(a.recorte(ids), self.calc, a.cfg, equipes), a


class TestRecorte(Base):
    def test_faturamento_igual_ao_das_metas(self):
        f, _ = self.ferramentas()
        regras = self.calc.regras()
        mov, _ = self.calc._movimento(regras, [ES, BA, EDIR], [dt.date(2026, 9, 1)])
        esperado = sum(v for por_p in mov.values() for pid, (v, _q) in por_p.items() if regras.grupo_produto(pid) != "fora")
        total = f.cur.execute("SELECT SUM(valor_liquido) FROM faturamento WHERE ano = 2026 AND mes = 9").fetchone()[0]
        self.assertAlmostEqual(total, esperado, places=6)
        # 1000+300+200+80 + 5000+700 (sem o produto fora) − 100 (motivo 1) − 250 (motivo 2, não cancelada)
        self.assertAlmostEqual(total, 6930.0, places=6)

    def test_regras_aplicadas(self):
        f, _ = self.ferramentas()
        c = f.cur
        self.assertEqual(c.execute("SELECT COUNT(*) FROM faturamento WHERE id_produto = 999").fetchone()[0], 0)
        self.assertEqual(c.execute("SELECT DISTINCT id_produto FROM faturamento WHERE id_cliente = 3").fetchall(), [(11469,)])
        # a venda ao funcionário 7 não leva o nome do cliente 7
        self.assertEqual(c.execute("SELECT cliente FROM faturamento WHERE tipo_cliente = 'FUNCIONARIO'").fetchone()[0],
                         "Funcionário cód. 7")
        self.assertEqual(c.execute("SELECT COUNT(*) FROM devolucoes").fetchone()[0], 4)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM devolucoes WHERE desconta").fetchone()[0], 2)
        self.assertEqual(c.execute("SELECT vendedor_carteira FROM clientes WHERE id_cliente = 2").fetchone()[0], "Thais")

    def test_acesso_restrito_so_ve_os_seus(self):
        a = criar_assistente(self.pasta, self.calc)
        ids = a.ids_do_escopo(None, {"ES"})
        self.assertEqual(ids, frozenset({ES}))
        f = Ferramentas(a.recorte(ids), self.calc, a.cfg, {"ES"})
        c = f.cur
        for tabela in ("faturamento", "devolucoes", "pedidos", "metas_vendedor", "metas_produto", "vendedores"):
            vistos = {r[0] for r in c.execute(f"SELECT DISTINCT id_vendedor FROM {tabela}").fetchall()}
            self.assertLessEqual(vistos, {ES}, tabela)
        self.assertEqual({r[0] for r in c.execute("SELECT id_cliente FROM clientes").fetchall()}, {1, 3})
        r, p = f.executar("buscar_cliente", {"texto": "padaria maria"})
        self.assertEqual(r["linhas"], [])
        r, p = f.executar("metas_e_realizado", {"visao": "ba", "meses": ["2026-09"]})
        self.assertIn("acesso", p["erro"])
        r, p = f.executar("metas_e_realizado", {"visao": "es", "meses": ["2026-09"]})
        self.assertIsNone(p["erro"])
        self.assertEqual([v["id"] for v in r["vendedores"]], [ES])

    def test_alguns_vendedores(self):
        a = criar_assistente(self.pasta, self.calc)
        self.assertEqual(a.ids_do_escopo({BA, EDIR}, None), frozenset({BA, EDIR}))
        self.assertIsNone(a.ids_do_escopo(None, None))
        self.assertEqual(a.ids_do_escopo(set(), None), frozenset())  # ainda sem vendedores escolhidos em Usuários

    def test_texto_do_acesso(self):
        """O "consulta …" da página, para os modos da tela Usuários."""
        a = criar_assistente(self.pasta, self.calc)
        self.assertEqual(a.descrever_escopo(None, None, None), "todos os vendedores")
        self.assertEqual(a.descrever_escopo(a.ids_do_escopo(None, {"BA", "EDIR"}), None, {"BA", "EDIR"}),
                         "vendedores das equipes BA e Edir")
        self.assertEqual(a.descrever_escopo(frozenset({ES}), {ES}, None), "1 vendedor: Rubens")
        self.assertEqual(a.descrever_escopo(frozenset(), set(), None), "nenhum vendedor (fale com o administrador)")

    def test_abas_de_metas_do_acesso(self):
        """app.py: a aba de Metas sem nenhum vendedor do acesso da pessoa fica escondida (com "só alguns", só contam
        os vendedores da planilha de metas)."""
        import app  # noqa: PLC0415 (o painel inteiro: só este teste precisa)
        fingido = SimpleNamespace(app=SimpleNamespace(calc=self.calc))
        todas = ["es", "ba", "edir", "outras_es", "produtos_ba", "produtos_es"]
        abas = lambda escopo, papel="visualizador": app.Manipulador._visoes_do_acesso(  # noqa: E731
            fingido, {"papel": papel, "visoes": todas, "escopo": escopo})
        self.assertEqual(abas({"modo": "equipes", "equipes": ["ES"]}), ["es", "outras_es", "produtos_es"])
        self.assertEqual(abas({"modo": "equipes", "equipes": ["EDIR"]}), ["edir", "produtos_ba"])
        self.assertEqual(abas({"modo": "alguns", "vendedores": [BA]}), ["ba", "produtos_ba"])
        self.assertEqual(abas({"modo": "alguns", "vendedores": [99999]}), [])  # sem meta na planilha
        self.assertEqual(abas({"modo": "todos"}), todas)
        self.assertEqual(abas(None), [])  # ainda sem vendedores escolhidos
        self.assertEqual(abas(None, "admin"), todas)

    def test_catalogo_da_tela_usuarios(self):
        """A lista do "só alguns" em Usuários: quem vendeu em 12 meses e, com com_metas, quem tem meta na planilha
        (com_meta diz quem aparece nas abas de Metas)."""
        a = criar_assistente(self.pasta, self.calc)
        simples = a.catalogo_vendedores()
        self.assertTrue(simples and all("com_meta" not in v for v in simples))
        cat = {v["id"]: v for v in a.catalogo_vendedores(com_metas=True)}
        self.assertLessEqual({v["id"] for v in simples}, set(cat))
        planilha = {m["id_vendedor"] for m in self.calc.metas.dados()}
        self.assertEqual({v for v, x in cat.items() if x["com_meta"]}, planilha & set(cat))
        self.assertEqual((cat[ES]["equipe"], cat[EDIR]["rotulo_equipe"]), ("ES", "Edir"))

    def test_recorte_reaproveitado_e_refeito_quando_regra_muda(self):
        a = criar_assistente(self.pasta, self.calc)
        r1 = a.recorte(None)
        self.assertIs(a.recorte(None), r1)
        cfg = self.calc.configuracao.atual()
        cfg["devolucoes"]["motivos"] = [1, 2, 3]
        self.calc.configuracao.salvar(cfg)
        self.assertIsNot(a.recorte(None), r1)


class TestFerramentas(Base):
    def test_sql_so_leitura(self):
        f, _ = self.ferramentas()
        bloqueados = ["DELETE FROM clientes", "CREATE TABLE x AS SELECT 1", "SELECT 1; SELECT 2",
                      "SELECT * FROM read_csv('config.ini')", "COPY clientes TO 'x.csv'", "ATTACH 'x.db'",
                      "SET threads = 4", "INSTALL httpfs", "SELECT * FROM glob('*')", "EXPLAIN SELECT 1",
                      "PRAGMA memory_limit = '4GB'"]
        for sql in bloqueados:
            _, p = f.executar("consultar_sql", {"sql": sql, "objetivo": "teste"})
            self.assertTrue(p["erro"], sql)
        r, p = f.executar("consultar_sql", {"sql": "WITH x AS (SELECT 1 AS a) SELECT a FROM x", "objetivo": "teste"})
        self.assertIsNone(p["erro"])
        self.assertEqual(r["linhas"], [[1]])

    def test_tempo_limite_e_linhas(self):
        f, _ = self.ferramentas(tempo_sql=0.3, max_linhas=5)
        _, p = f.executar("consultar_sql", {"sql": "SELECT count(*) FROM range(1000000000) a, range(1000) b", "objetivo": "x"})
        self.assertIn("interrompida", p["erro"])
        r, p = f.executar("consultar_sql", {"sql": "SELECT * FROM range(100)", "objetivo": "x"})
        self.assertEqual(len(r["linhas"]), 5)
        self.assertIn("cortado", r["aviso"])
        # o cursor continua bom depois da interrupção
        self.assertEqual(f.executar("consultar_sql", {"sql": "SELECT 2", "objetivo": "x"})[0]["linhas"], [[2]])

    def test_resumo_vendas(self):
        f, _ = self.ferramentas()
        r, p = f.executar("resumo_vendas", {"de": "2026-09-01", "ate": "2026-09-30", "clientes": [1]})
        self.assertIsNone(p["erro"])
        self.assertEqual(r["total"]["valor_bruto"], 1300.0)
        self.assertEqual(r["total"]["valor_devolvido"], 100.0)
        self.assertEqual(r["total"]["valor_liquido"], 1200.0)
        r, p = f.executar("resumo_vendas", {"de": "2026-08-01", "ate": "2026-09-30", "agrupar_por": ["mes", "equipe"]})
        self.assertEqual(r["colunas"][:2], ["mes", "equipe"])
        self.assertEqual(r["linhas"][0][0], "2026-08")
        r, p = f.executar("resumo_vendas", {"de": "2026-09-01", "ate": "2026-09-30", "clientes": [7]})
        self.assertEqual(r["total"]["valor_bruto"], 0.0)  # o 7 do funcionário não é o cliente 7
        _, p = f.executar("resumo_vendas", {"de": "2026-09-30", "ate": "2026-09-01"})
        self.assertTrue(p["erro"])
        _, p = f.executar("resumo_vendas", {"de": "2026-09-01", "ate": "2026-09-30", "agrupar_por": ["mes", "dia", "uf"]})
        self.assertTrue(p["erro"])
        _, p = f.executar("resumo_vendas", {"de": "2026-09-01", "ate": "2026-09-30", "inventado": 1})
        self.assertTrue(p["erro"])

    def test_buscas(self):
        f, _ = self.ferramentas()
        r, _ = f.executar("buscar_cliente", {"texto": "joão"})
        self.assertEqual(r["linhas"][0][0], 1)
        r, _ = f.executar("buscar_cliente", {"texto": "3"})
        self.assertEqual(r["linhas"][0][0], 3)
        r, _ = f.executar("buscar_cliente", {"texto": "acougue"})  # sem acento acha "AÇOUGUE" e "ACOUGUE"
        self.assertEqual(r["linhas"][0][0], 3)
        r, _ = f.executar("buscar_produto", {"texto": "mussarela"})
        self.assertEqual(r["linhas"][0][0], 32)
        r, _ = f.executar("buscar_vendedor", {"texto": ""})
        self.assertEqual({x[0] for x in r["linhas"]}, {ES, BA, EDIR})

    def test_gerar_arquivo(self):
        f, _ = self.ferramentas(max_linhas=5)
        sql = 'SELECT range AS "Código", range * 1.5 AS "Valor (R$)" FROM range(300)'
        r, p = f.executar("gerar_arquivo",
                          {"formato": "excel", "titulo": " Lista  grande ", "descricao": "", "sql": sql})
        self.assertIsNone(p["erro"])
        self.assertEqual(r["linhas"], 300)  # o arquivo leva tudo, mesmo com max_linhas = 5 para a IA
        self.assertEqual(len(r["amostra"]), 10)
        self.assertEqual([c["formato"] for c in r["colunas"]], ["codigo", "reais"])
        arquivo, = f.arquivos
        self.assertEqual((arquivo["titulo"], arquivo["formato"], arquivo["linhas"], arquivo["cortado"], arquivo["sql"]),
                         ("Lista grande", "excel", 300, False, sql))
        self.assertIn("preparado, com 300 linhas", p["resumo"])
        # o PDF vai até 2.000 linhas, e a IA fica sabendo que cortou
        r, p = f.executar("gerar_arquivo",
                          {"formato": "pdf", "titulo": "x", "descricao": "", "sql": "SELECT * FROM range(2500)"})
        self.assertEqual(r["linhas"], 2000)
        self.assertIn("Excel", r["aviso"])
        self.assertTrue(f.arquivos[-1]["cortado"])
        # com erro, nada fica guardado
        for args in ({"formato": "csv", "titulo": "x", "descricao": "", "sql": "SELECT 1"},
                     {"formato": "excel", "titulo": " ", "descricao": "", "sql": "SELECT 1"},
                     {"formato": "excel", "titulo": "x", "descricao": "", "sql": "DROP TABLE clientes"},
                     {"formato": "excel", "titulo": "x", "descricao": "", "sql": "SELECT * FROM clientes WHERE false"}):
            _, p = f.executar("gerar_arquivo", args)
            self.assertTrue(p["erro"], args)
        self.assertEqual(len(f.arquivos), 2)


class TestLaco(Base):
    def test_pergunta_com_ferramentas(self):
        pensamento = bloco_pensamento()
        primeira = resposta(pensamento, bloco_ferramenta("t1", "buscar_cliente", {"texto": "mercado do joao"}),
                            parada="tool_use", cache_escrita=3000)
        segunda = resposta(bloco_ferramenta("t2", "resumo_vendas", {"de": "2026-09-01", "ate": "2026-09-30", "clientes": [1]}),
                           bloco_ferramenta("t3", "consultar_sql", {"sql": "DROP TABLE clientes", "objetivo": "x"}),
                           parada="tool_use", cache_leitura=3000)
        terceira = resposta(bloco_texto("O **Mercado do João** comprou R$ 1.200,00 líquidos em setembro."), cache_leitura=3500)
        api = ClienteFalso([primeira, segunda, terceira])
        a = criar_assistente(self.pasta, self.calc, cliente=api)
        r = a.responder(USUARIO_VIS, [{"papel": "usuario", "texto": "quanto o mercado do joão comprou em setembro?"}],
                        None, None)
        self.assertIn("1.200,00", r["resposta"])
        self.assertEqual([p["ferramenta"] for p in r["passos"]], ["buscar_cliente", "resumo_vendas", "consultar_sql"])
        self.assertTrue(r["passos"][2]["erro"])
        self.assertIn("buscar_cliente", r["consultas"])
        self.assertEqual(len(api.pedidos), 3)
        # a resposta da API volta inteira e sem mudança, com o bloco de pensamento
        msgs = api.pedidos[1]["messages"]
        self.assertIs(msgs[1]["content"], primeira.content)
        self.assertIs(msgs[1]["content"][0], pensamento)
        resultado = msgs[2]["content"][0]
        self.assertEqual(resultado["tool_use_id"], "t1")
        self.assertEqual(json.loads(resultado["content"])["linhas"][0][0], 1)
        erro = api.pedidos[2]["messages"][4]["content"][1]
        self.assertEqual((erro["tool_use_id"], erro.get("is_error")), ("t3", True))
        # instruções fixas com cache e a parte do dia depois; nada de thinking/temperature
        p = api.pedidos[0]
        self.assertEqual(p["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertIn("Quem pergunta: Visualizador", p["system"][1]["text"])
        self.assertEqual(p["fallbacks"], "default")
        self.assertNotIn("thinking", p)
        self.assertNotIn("temperature", p)
        self.assertNotIn("tool_choice", p)
        self.assertEqual(api.pedidos[0]["system"], api.pedidos[2]["system"])
        self.assertEqual(api.pedidos[0]["tools"], api.pedidos[2]["tools"])
        # custo: 3 chamadas de 1000 de entrada + 100 de saída, mais cache
        esperado = (3000 * 4 + 300 * 20 + 6500 * 0.20 + 3000 * 5) / 1e6
        self.assertEqual(r["uso"], {"segundos": r["uso"]["segundos"]})  # visualizador não vê custo
        registro, = a.registro.registros
        self.assertAlmostEqual(registro["uso"]["custo"], esperado, places=6)
        self.assertEqual(registro["pergunta"], "quanto o mercado do joão comprou em setembro?")
        self.assertEqual((registro["usuario"], registro["login"], registro["conversa"]), (USUARIO_VIS["id"], "vis", None))
        self.assertEqual([p["ferramenta"] for p in registro["passos"]], ["buscar_cliente", "resumo_vendas", "consultar_sql"])
        self.assertEqual(r["restantes"], 49)

    def test_historico_so_texto_com_consultas_anteriores(self):
        api = ClienteFalso([resposta(bloco_texto("Em agosto foram R$ 4.000,00."))] * 2)
        a = criar_assistente(self.pasta, self.calc, cliente=api)
        # resposta longa no histórico não trava a conversa; a pergunta vai até 50 mil caracteres
        longa = [{"papel": "usuario", "texto": "liste tudo"}, {"papel": "assistente", "texto": "y" * 100000},
                 {"papel": "usuario", "texto": "z" * 50000}]
        a.responder(USUARIO_ADMIN, longa, None, None)
        self.assertEqual(len(api.pedidos[0]["messages"][1]["content"]), 100000)
        with self.assertRaises(ErroAssistente):
            a.responder(USUARIO_ADMIN, [*longa[:2], {"papel": "usuario", "texto": "z" * 50001}], None, None)
        api.pedidos.clear()
        conversa = [
            {"papel": "usuario", "texto": "quanto a padaria da maria comprou em setembro?"},
            {"papel": "assistente", "texto": "R$ 4.750,00.", "consultas": 'buscar_cliente{"texto":"padaria"} -> 2 PADARIA'},
            {"papel": "usuario", "texto": "e em agosto?"},
        ]
        a.responder(USUARIO_ADMIN, conversa, None, None)
        msgs = api.pedidos[0]["messages"]
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "user"])
        self.assertEqual(msgs[1]["content"], "R$ 4.750,00.")
        self.assertTrue(msgs[2]["content"].startswith("<consultas_anteriores>\nbuscar_cliente"))
        self.assertTrue(msgs[2]["content"].endswith("e em agosto?"))
        with self.assertRaises(ErroAssistente):
            a.responder(USUARIO_ADMIN, [{"papel": "usuario", "texto": "a"}, {"papel": "usuario", "texto": "b"}], None, None)

    def test_limite_de_passos_forca_resposta(self):
        def sempre_ferramenta(pedido):
            if pedido.get("tool_choice") == {"type": "none"}:
                return resposta(bloco_texto("Resposta com o que deu para consultar."))
            return resposta(bloco_ferramenta(f"t{len(api.pedidos)}", "buscar_vendedor", {"texto": ""}), parada="tool_use")
        api = ClienteFalso([sempre_ferramenta] * 4)
        a = criar_assistente(self.pasta, self.calc, cliente=api, max_passos=2)
        r = a.responder(USUARIO_ADMIN, [{"papel": "usuario", "texto": "liste tudo"}], None, None)
        self.assertEqual(len(api.pedidos), 3)
        self.assertEqual(api.pedidos[2]["tool_choice"], {"type": "none"})
        self.assertIn("muitas consultas", r["aviso"])
        self.assertIn("custo", r["uso"])  # administrador vê o custo

    def test_recusa(self):
        api = ClienteFalso([resposta(parada="refusal")])
        a = criar_assistente(self.pasta, self.calc, cliente=api)
        r = a.responder(USUARIO_ADMIN, [{"papel": "usuario", "texto": "x"}], None, None)
        self.assertIn("recusou", r["aviso"])

    def test_limites(self):
        api = ClienteFalso([resposta(bloco_texto("ok"))] * 3)
        a = criar_assistente(self.pasta, self.calc, cliente=api, limite_diario=2)
        pergunta = [{"papel": "usuario", "texto": "x"}]
        a.responder(USUARIO_VIS, pergunta, None, None)
        a.responder(USUARIO_VIS, pergunta, None, None)
        with self.assertRaises(ErroAssistente) as e:
            a.responder(USUARIO_VIS, pergunta, None, None)
        self.assertEqual(e.exception.status, 429)
        self.assertEqual(len(api.pedidos), 2)  # a terceira nem chamou a IA
        # o limite vem do registro (no banco): continua valendo quando o painel reinicia
        b = criar_assistente(self.pasta, self.calc, cliente=api, limite_diario=2, registro=a.registro)
        self.assertEqual(b.restantes(USUARIO_VIS), 0)
        self.assertIsNone(b.restantes(USUARIO_ADMIN))
        self.assertEqual(b.uso()["por_usuario"][0]["perguntas"], 2)
        self.assertEqual(b.uso()["limites"]["padrao"]["perguntas_dia"], 2)

    def test_limite_de_gasto_do_dia(self):
        api = ClienteFalso([resposta(bloco_texto("ok"))] * 2)
        a = criar_assistente(self.pasta, self.calc, cliente=api, limite_custo_dia=0.001)
        a.responder(USUARIO_ADMIN, [{"papel": "usuario", "texto": "x"}], None, None)  # 1000 de entrada: US$ 0,006
        with self.assertRaises(ErroAssistente) as e:
            a.responder(USUARIO_ADMIN, [{"papel": "usuario", "texto": "x"}], None, None)
        self.assertIn("limite de gasto", str(e.exception))

    def limites(self, a, **cfg):
        """Salva os limites como a tela Configurações do assistente › Limites manda."""
        base = {"total_dia": None, "total_mes": None,
                "padrao": {"perguntas_dia": None, "custo_dia": None, "custo_mes": None}, "usuarios": {}}
        return a.limites.salvar({**base, **cfg})

    def test_limite_proprio_vale_no_lugar_do_padrao(self):
        api = ClienteFalso([resposta(bloco_texto("ok"))] * 5)
        a = criar_assistente(self.pasta, self.calc, cliente=api)
        self.limites(a, padrao={"perguntas_dia": 1}, usuarios={str(USUARIO_VIS["id"]): {"perguntas_dia": 3}})
        pergunta = [{"papel": "usuario", "texto": "x"}]
        self.assertEqual(a.restantes(USUARIO_VIS), 3)
        r = a.responder(USUARIO_VIS, pergunta, None, None)
        self.assertEqual(r["restantes"], 2)
        outro = {**USUARIO_VIS, "id": 7, "login": "outro"}  # sem limite próprio: o padrão
        a.responder(outro, pergunta, None, None)
        with self.assertRaises(ErroAssistente) as e:
            a.responder(outro, pergunta, None, None)
        self.assertIn("limite de 1 pergunta por dia", str(e.exception))
        # o administrador sem limite próprio não tem limite por pessoa; com um, vale o dele
        self.assertIsNone(a.restantes(USUARIO_ADMIN))
        a.responder(USUARIO_ADMIN, pergunta, None, None)
        self.limites(a, usuarios={str(USUARIO_ADMIN["id"]): {"perguntas_dia": 1}})
        self.assertEqual(a.restantes(USUARIO_ADMIN), 0)
        with self.assertRaises(ErroAssistente):
            a.responder(USUARIO_ADMIN, pergunta, None, None)
        self.assertEqual(len(api.pedidos), 3)

    def test_limite_zero_barra_e_vazio_libera(self):
        api = ClienteFalso([resposta(bloco_texto("ok"))] * 2)
        a = criar_assistente(self.pasta, self.calc, cliente=api)
        self.limites(a, usuarios={str(USUARIO_VIS["id"]): {"perguntas_dia": 0}})
        with self.assertRaises(ErroAssistente) as e:
            a.responder(USUARIO_VIS, [{"papel": "usuario", "texto": "x"}], None, None)
        self.assertIn("sem perguntas", str(e.exception))
        self.limites(a, usuarios={str(USUARIO_VIS["id"]): {"perguntas_dia": ""}})  # vazio: sem limite
        self.assertIsNone(a.restantes(USUARIO_VIS))
        r = a.responder(USUARIO_VIS, [{"papel": "usuario", "texto": "x"}], None, None)
        self.assertIsNone(r["restantes"])

    def test_limite_de_gasto_da_pessoa(self):
        api = ClienteFalso([resposta(bloco_texto("ok"))] * 4)  # cada uma: 1000 de entrada, US$ 0,006
        a = criar_assistente(self.pasta, self.calc, cliente=api)
        pergunta = [{"papel": "usuario", "texto": "x"}]
        self.limites(a, padrao={"custo_dia": 0.005})
        a.responder(USUARIO_VIS, pergunta, None, None)  # a que começou termina, mesmo passando do limite
        with self.assertRaises(ErroAssistente) as e:
            a.responder(USUARIO_VIS, pergunta, None, None)
        self.assertIn("limite de uso do Assistente de hoje", str(e.exception))
        self.assertNotIn("US$", str(e.exception))  # quem pergunta não vê o custo
        outro = {**USUARIO_VIS, "id": 7, "login": "outro"}
        a.responder(outro, pergunta, None, None)  # o gasto é de cada um
        self.limites(a, padrao={"custo_mes": 0.01})  # sem limite do dia: o do mês (US$ 0,006 de 0,01)
        a.responder(USUARIO_VIS, pergunta, None, None)
        with self.assertRaises(ErroAssistente) as e:
            a.responder(USUARIO_VIS, pergunta, None, None)
        self.assertIn("deste mês", str(e.exception))
        self.assertEqual(len(api.pedidos), 3)

    def test_limite_de_gasto_total_do_mes(self):
        api = ClienteFalso([resposta(bloco_texto("ok"))] * 2)
        a = criar_assistente(self.pasta, self.calc, cliente=api)
        self.limites(a, total_mes=0.001)
        a.responder(USUARIO_ADMIN, [{"papel": "usuario", "texto": "x"}], None, None)
        with self.assertRaises(ErroAssistente) as e:  # vale para todo mundo, administrador também
            a.responder(USUARIO_VIS, [{"papel": "usuario", "texto": "x"}], None, None)
        self.assertIn("limite de gasto do mês", str(e.exception))

    def test_limites_invalidos(self):
        a = criar_assistente(self.pasta, self.calc)
        for cfg in ({"padrao": {"perguntas_dia": 1.5}}, {"padrao": {"perguntas_dia": -1}},
                    {"total_dia": "muito"}, {"usuarios": {"abc": {}}}, {"usuarios": {"3": {"custo_mes": -2}}}):
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                self.limites(a, **cfg)
        cfg = self.limites(a, total_dia="1,5", usuarios={"3": {"custo_dia": "0,25"}})
        self.assertEqual((cfg["total_dia"], cfg["usuarios"]["3"]),
                         (1.5, {"perguntas_dia": None, "custo_dia": 0.25, "custo_mes": None}))

    def test_registro_fora_do_ar_nao_perde_a_resposta(self):
        registro = RegistroFalso()
        a = criar_assistente(self.pasta, self.calc, cliente=ClienteFalso([resposta(bloco_texto("R$ 10,00."))]),
                             registro=registro)
        registro.contagem = lambda usuario: dict.fromkeys(("perguntas_dia", "custo_dia", "custo_mes", "total_dia",
                                                            "total_mes"), 0)  # a contagem antes da pergunta funcionou
        registro.fora_do_ar = True                  # e o banco caiu durante a resposta
        with self.assertLogs("bi.assistente", "ERROR") as logs:
            r = a.responder(USUARIO_VIS, [{"papel": "usuario", "texto": "x"}], None, None)
        self.assertEqual(r["resposta"], "R$ 10,00.")
        self.assertIn('"pergunta": "x"', logs.output[0])
        self.assertIsNone(a.pendente(USUARIO_VIS["id"]))

    def test_banco_fora_do_ar_antes_da_pergunta(self):
        registro = RegistroFalso()
        registro.contagem = lambda usuario: (_ for _ in ()).throw(BancoForaDoAr("fora"))
        api = ClienteFalso([])
        a = criar_assistente(self.pasta, self.calc, cliente=api, registro=registro)
        with self.assertRaises(BancoForaDoAr):
            a.responder(USUARIO_VIS, [{"papel": "usuario", "texto": "x"}], None, None)
        self.assertEqual(api.pedidos, [])
        self.assertIsNone(a.pendente(USUARIO_VIS["id"]))  # a reserva foi desfeita

    def test_acesso_sem_vendedores(self):
        a = criar_assistente(self.pasta, self.calc, cliente=ClienteFalso([]))
        with self.assertRaises(ErroAssistente) as e:
            a.responder(USUARIO_VIS, [{"papel": "usuario", "texto": "x"}], set(), None)
        self.assertEqual(e.exception.status, 403)

    def test_sem_chave_ou_sem_detalhe(self):
        a = criar_assistente(self.pasta, self.calc, chave="")
        self.assertFalse(a.configurado)
        with self.assertRaises(ErroAssistente) as e:
            a.responder(USUARIO_ADMIN, [{"papel": "usuario", "texto": "x"}], None, None)
        self.assertEqual(e.exception.status, 503)
        self.calc.cache.sem_detalhe = True
        b = criar_assistente(self.pasta, self.calc, cliente=ClienteFalso([]))
        with self.assertRaises(ErroAssistente) as e:
            b.responder(USUARIO_ADMIN, [{"papel": "usuario", "texto": "x"}], None, None)
        self.assertIn("por cliente", str(e.exception))


class TestHistorico(Base):
    """Conversas guardadas no servidor (no site): o Assistente lê a conversa do histórico e grava cada resposta."""

    def assistente(self, roteiro):
        self.conversas = ConversasFalsas()
        self.api = ClienteFalso(roteiro)
        return criar_assistente(self.pasta, self.calc, cliente=self.api, conversas=self.conversas)

    def test_conversa_nova_e_continuacao(self):
        visto = {}

        def durante(pedido):
            visto["pendente"] = a.pendente(USUARIO_VIS["id"])
            return resposta(bloco_texto("Em agosto foram R$ 4.000,00."))
        a = self.assistente([
            resposta(bloco_ferramenta("t1", "buscar_cliente", {"texto": "padaria"}), parada="tool_use"),
            resposta(bloco_texto("R$ 4.750,00.")),
            durante,
        ])
        r = a.perguntar(USUARIO_VIS, None, "  quanto a padaria da maria comprou em setembro?  ", None, None)
        id_ = r["conversa"]["id"]
        self.assertEqual(r["conversa"]["titulo"], "quanto a padaria da maria comprou em setembro?")
        guardada = self.conversas.dados[id_]
        self.assertEqual(guardada["usuario"], USUARIO_VIS["id"])
        self.assertEqual([m["papel"] for m in guardada["mensagens"]], ["usuario", "assistente"])
        self.assertEqual(guardada["mensagens"][1]["texto"], "R$ 4.750,00.")
        self.assertEqual(guardada["mensagens"][1]["passos"][0]["ferramenta"], "buscar_cliente")
        self.assertIsNone(a.pendente(USUARIO_VIS["id"]))
        self.assertEqual(a.registro.registros[0]["conversa"], id_)  # o registro de uso aponta a conversa

        r = a.perguntar(USUARIO_VIS, id_, "e em agosto?", None, None)
        self.assertEqual(r["conversa"]["id"], id_)
        # a pergunta seguinte leva a conversa gravada, com o resumo das consultas anteriores
        msgs = self.api.pedidos[-1]["messages"]
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "user"])
        self.assertEqual(msgs[1]["content"], "R$ 4.750,00.")
        self.assertTrue(msgs[2]["content"].startswith("<consultas_anteriores>\nbuscar_cliente"))
        self.assertEqual(len(guardada["mensagens"]), 4)
        # enquanto responde, a pergunta aparece como pendente (para outra aba ou depois de recarregar)
        self.assertEqual({k: v for k, v in visto["pendente"].items() if k != "segundos"},
                         {"conversa": id_, "nova": False, "pergunta": "e em agosto?"})
        self.assertIsNone(a.pendente(USUARIO_VIS["id"]))

    def test_erro_nao_grava(self):
        def falha(pedido):
            raise RuntimeError("a API caiu")
        a = self.assistente([falha])
        with self.assertRaises(Exception):
            a.perguntar(USUARIO_VIS, None, "x", None, None)
        self.assertEqual(self.conversas.dados, {})
        self.assertIsNone(a.pendente(USUARIO_VIS["id"]))

    def test_conversa_de_outra_pessoa_ou_inexistente(self):
        a = self.assistente([resposta(bloco_texto("ok"))])
        id_ = a.perguntar(USUARIO_VIS, None, "x", None, None)["conversa"]["id"]
        for conversa in (id_, "nao-e-um-id", "00000000-0000-0000-0000-000000000000"):
            with self.assertRaises(ErroAssistente) as e:
                a.perguntar(USUARIO_ADMIN, conversa, "e agora?", None, None)
            self.assertEqual(e.exception.status, 404)
        self.assertEqual(len(self.api.pedidos), 1)

    def test_banco_fora_do_ar_nem_chama_a_ia(self):
        a = self.assistente([resposta(bloco_texto("ok"))])
        id_ = a.perguntar(USUARIO_VIS, None, "x", None, None)["conversa"]["id"]
        self.conversas.fora_do_ar = True
        for conversa in (None, id_):
            with self.assertRaises(ErroAssistente) as e:
                a.perguntar(USUARIO_VIS, conversa, "e agora?", None, None)
            self.assertEqual(e.exception.status, 503)
        self.assertEqual(len(self.api.pedidos), 1)

    def test_limites_da_conversa(self):
        a = self.assistente([])
        id_ = "11111111-1111-1111-1111-111111111111"
        par = [{"papel": "usuario", "texto": "x"}, {"papel": "assistente", "texto": "y"}]
        self.conversas.dados[id_] = {"usuario": USUARIO_VIS["id"], "titulo": "x", "mensagens": par * 100}
        with self.assertRaises(ErroAssistente) as e:
            a.perguntar(USUARIO_VIS, id_, "mais uma", None, None)
        self.assertIn("limite de 100 perguntas", str(e.exception))
        for pergunta in ("", "   ", "x" * 50001):
            with self.assertRaises(ErroAssistente):
                a.perguntar(USUARIO_VIS, None, pergunta, None, None)
        self.assertEqual(self.api.pedidos, [])


class TestArquivo(Base):
    """O arquivo preparado numa resposta e montado no download: a consulta guardada roda de novo, no acesso de quem
    baixa."""

    POR_VENDEDOR = ('SELECT vendedor AS "Vendedor", round(SUM(valor_liquido), 2) AS "Venda líquida (R$)" '
                    "FROM faturamento WHERE ano = 2026 AND mes = 9 GROUP BY ALL ORDER BY 2 DESC")

    def preparar(self, sql, formato="excel", credito=False):
        conversas = ConversasFalsas()
        api = ClienteFalso([
            resposta(bloco_ferramenta("t1", "gerar_arquivo", {"formato": formato, "titulo": "Vendas por vendedor",
                                                              "descricao": "setembro de 2026", "sql": sql}),
                     parada="tool_use"),
            resposta(bloco_texto("O arquivo traz **3 vendedores**, de setembro de 2026.")),
        ])
        a = criar_assistente(self.pasta, self.calc, cliente=api, conversas=conversas)
        r = a.perguntar(USUARIO_ADMIN, None, "manda as vendas por vendedor", None, None, credito=credito)
        guardada = conversas.dados[r["conversa"]["id"]]["mensagens"][1]
        self.assertEqual(guardada["arquivos"], r["arquivos"])  # a conversa guarda a consulta, para o download
        return a, r

    @unittest.skipUnless(TEM_XLSX, "sem o pacote XlsxWriter")
    def test_excel_com_o_acesso_de_quem_baixa(self):
        a, r = self.preparar(self.POR_VENDEDOR)
        arquivo, = r["arquivos"]
        self.assertEqual(arquivo["linhas"], 3)
        conteudo, nome, tipo = a.arquivo(USUARIO_ADMIN, arquivo, r["resposta"], None, None)
        self.assertRegex(nome, r"^Vendas por vendedor - \d{4}-\d{2}-\d{2}\.xlsx$")
        self.assertIn("spreadsheetml", tipo)
        linhas = ler_excel(conteudo, {"v": "Vendedor", "r": "Venda líquida (R$)"})
        self.assertEqual([(ln["v"], float(ln["r"])) for ln in linhas],
                         [("Thais", 4750.0), ("Rubens", 1480.0), ("Edir", 700.0)])
        # quem só vê o ES baixa só o ES: vale o acesso de quem baixa, agora
        conteudo, _, _ = a.arquivo(USUARIO_VIS, arquivo, r["resposta"], None, {"ES"})
        self.assertEqual([ln["v"] for ln in ler_excel(conteudo, {"v": "Vendedor"})], ["Rubens"])
        with self.assertRaises(ErroAssistente) as e:
            a.arquivo(USUARIO_VIS, arquivo, r["resposta"], set(), None)
        self.assertEqual(e.exception.status, 403)

    @unittest.skipUnless(TEM_PDF, "sem o pacote fpdf2")
    def test_pdf(self):
        a, r = self.preparar(self.POR_VENDEDOR, formato="pdf")
        conteudo, nome, tipo = a.arquivo(USUARIO_ADMIN, r["arquivos"][0], r["resposta"], None, None)
        self.assertTrue(conteudo.startswith(b"%PDF"))
        self.assertTrue(nome.endswith(".pdf"))
        self.assertEqual(tipo, "application/pdf")

    def test_credito_so_para_quem_tem_a_pagina(self):
        a, r = self.preparar('SELECT cliente AS "Cliente", saldo AS "Saldo (R$)" FROM titulos_receber', credito=True)
        with self.assertRaises(ErroAssistente) as e:
            a.arquivo(USUARIO_VIS, r["arquivos"][0], r["resposta"], None, None, credito=False)
        self.assertEqual(e.exception.status, 400)
        self.assertIn("titulos_receber", str(e.exception))

    def test_arquivo_invalido_ou_sem_o_pacote(self):
        a, r = self.preparar(self.POR_VENDEDOR)
        with self.assertRaises(ErroAssistente) as e:
            a.arquivo(USUARIO_ADMIN, {**r["arquivos"][0], "formato": "csv"}, "", None, None)
        self.assertEqual(e.exception.status, 404)
        with mock.patch("bi.arquivos.importlib.import_module", side_effect=ImportError):
            with self.assertRaises(ErroAssistente) as e:
                a.arquivo(USUARIO_ADMIN, r["arquivos"][0], "", None, None)
        self.assertEqual(e.exception.status, 503)
        self.assertIn("pip install XlsxWriter", str(e.exception))

if __name__ == "__main__":
    unittest.main()
