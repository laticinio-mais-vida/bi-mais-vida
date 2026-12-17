"""As tabelas do banco do painel que o Assistente lê (bi/tabelas_painel.py): cada uma com o corte da página de onde
vem, sem os dados que nunca entram, e lidas pelo consultar_sql de sempre.

Rodar na raiz do projeto, com o banco de teste: BI_TESTE_POSTGRES=postgresql://bi@localhost:5432/bi_teste
python -m unittest discover -s tests
"""
from __future__ import annotations

import datetime as dt
import json
import re
import tempfile
import unittest
import uuid
from pathlib import Path

from bi.acesso import PAGINAS, Usuarios
from bi.assistente import ESQUEMA, Ferramentas, TabelasExtras
from bi.credito import Credito
from bi.manejo import ConfigManejo, Manejo
from bi.tabelas_painel import ADMIN, TABELAS, TabelasDoPainel, colunas_de
from tests.apoio import BA, ES, NOMES, BaseBanco, criar_assistente, criar_calc

D = dt.date
HOJE = D(2026, 10, 5)
AGORA = dt.datetime(2026, 10, 5, 12, 0)
SHA = "{:064x}".format


class TestCatalogo(unittest.TestCase):
    def test_esquema_descreve_todas_as_tabelas_e_colunas(self):
        nomes = list(TABELAS)
        for k, nome in enumerate(nomes):
            inicio = ESQUEMA.index(f"\n{nome} — ")
            fim = min([ESQUEMA.index(f"\n{n} — ") for n in nomes[k + 1:k + 2]] or [ESQUEMA.index("\nExemplos:")])
            trecho = ESQUEMA[inicio:fim]
            faltam = [c for c in colunas_de(nome) if not re.search(rf"\b{c}\b", trecho)]
            self.assertFalse(faltam, f"o ESQUEMA de bi/assistente.py não descreve {faltam} de {nome}")

    def test_requisitos_e_o_que_nunca_entra(self):
        for nome, (requisito, colunas, metodo) in TABELAS.items():
            self.assertTrue(requisito == ADMIN or requisito in PAGINAS, nome)
            self.assertTrue(hasattr(TabelasDoPainel, metodo), nome)
            for proibida in ("senha", "sessao", "token", "hash", "segredo", "cpf"):
                self.assertNotIn(proibida, colunas.lower(), nome)
        for nome in ("parametros", "usuarios", "conversas", "mensagens", "chaves_api", "google_contas"):
            self.assertNotIn(nome, TABELAS)


class Base(BaseBanco):
    def setUp(self):
        super().setUp()
        self._pasta = tempfile.TemporaryDirectory()
        self.calc = criar_calc(Path(self._pasta.name))
        self.credito = Credito(self.calc.cache, lambda: dict(NOMES))
        self.manejo = Manejo(self.banco, self.calc, ConfigManejo(self.banco), lambda: dict(NOMES), True,
                             hoje=lambda: HOJE)
        self.tabelas = TabelasDoPainel(self.banco, self.credito, Usuarios(self.banco), self.manejo,
                                       agora=lambda: AGORA)
        self.chefe = self.pessoa("chefe", "admin")
        self.ana = self.pessoa("ana", paginas=["gestao", "credito", "manejo", "assistente"])
        self.bia = self.pessoa("bia", paginas=["gestao", "assistente"])

    def tearDown(self):
        self.calc.cache._con.close()
        self._pasta.cleanup()
        super().tearDown()

    def pessoa(self, login: str, papel: str = "visualizador", paginas=None) -> dict:
        id_ = self.criar_usuario(login, papel, paginas)
        return {"id": id_, "login": login, "nome": login.title(), "papel": papel,
                "paginas": list(PAGINAS) if papel == "admin" else paginas}

    def sql(self, comando: str, params=()):
        with self.banco.conexao() as con:
            cur = con.execute(comando, list(params))
            return cur.fetchone()[0] if cur.description else None

    def ler(self, quem: dict, nome: str, ids=None):
        """As linhas da tabela como a pessoa as recebe (dicionários), ou o motivo de ela não ter a tabela."""
        tabelas, negadas = self.tabelas.extras(quem, quem["paginas"], lambda: ids)
        if nome in negadas:
            return negadas[nome]
        colunas, carregar = tabelas[nome]
        linhas = carregar()
        self.assertTrue(all(len(r) == len(colunas_de(nome)) for r in linhas), nome)
        return [dict(zip(colunas_de(nome), r)) for r in linhas]

    def consultar(self, quem: dict, sql: str, ids=None) -> list:
        """O resultado da consulta pelo consultar_sql da IA (a tabela é montada no DuckDB com os tipos das colunas)."""
        a = criar_assistente(Path(self._pasta.name), self.calc)
        tabelas, negadas = self.tabelas.extras(quem, quem["paginas"], lambda: ids)
        f = Ferramentas(a.recorte(None), self.calc, a.cfg, None, extras=TabelasExtras(tabelas, negadas))
        r, p = f.executar("consultar_sql", {"sql": sql, "objetivo": "teste"})
        self.assertIsNone(p["erro"], sql)
        return r["linhas"]


class TestTarefas(Base):
    def setUp(self):
        super().setUp()
        ana, bia, chefe = self.ana["id"], self.bia["id"], self.chefe["id"]
        # a tarefa da Ana, com a Bia; venceu às 10h de hoje
        self.t1 = self.sql("INSERT INTO agenda_tarefas (criador, titulo, prazo, hora) VALUES (%s, 'Inventário', %s, "
                           "'10:00') RETURNING id", [ana, HOJE])
        for pessoa, autonomia in ((ana, False), (bia, True)):
            self.sql("INSERT INTO agenda_tarefa_pessoas (tarefa, usuario, autonomia) VALUES (%s, %s, %s)",
                     [self.t1, pessoa, autonomia])
        self.s1 = self.sql("INSERT INTO agenda_subtarefas (tarefa, responsavel, titulo, prazo, criada_por) "
                           "VALUES (%s, %s, 'Contar o estoque', %s, %s) RETURNING id", [self.t1, bia, HOJE, ana])
        self.sql("INSERT INTO agenda_justificativas (tarefa, subtarefa, usuario, prazo, texto) "
                 "VALUES (%s, %s, %s, %s, 'Faltou a chave do depósito')", [self.t1, self.s1, bia, D(2026, 10, 2)])
        self.sql("INSERT INTO notificacoes (usuario, tipo, texto, tarefa, autor) VALUES (%s, 'incluido', "
                 "'Ana incluiu você em Inventário', %s, %s)", [bia, self.t1, ana])
        # a tarefa do administrador, só dele, sem horário (vence quando o dia acaba) e já concluída
        self.t2 = self.sql("INSERT INTO agenda_tarefas (criador, titulo, prazo, concluida_em, concluida_por) "
                           "VALUES (%s, 'Fechar o mês', %s, now(), %s) RETURNING id", [chefe, D(2026, 9, 30), chefe])
        self.sql("INSERT INTO agenda_tarefa_pessoas (tarefa, usuario) VALUES (%s, %s)", [self.t2, chefe])

    def test_cada_um_ve_so_as_tarefas_de_que_participa(self):
        da_ana, da_bia, do_chefe = (self.ler(q, "tarefas") for q in (self.ana, self.bia, self.chefe))
        self.assertEqual([t["titulo"] for t in da_ana], ["Inventário"])
        self.assertEqual([(t["titulo"], t["voce_criou"], t["criada_por"]) for t in da_bia], [("Inventário", False, "Ana")])
        self.assertEqual([t["titulo"] for t in do_chefe], ["Fechar o mês"])  # nem o administrador vê a dos outros
        t, = da_ana
        self.assertEqual((t["prazo"], t["hora"], t["vence_em"], t["atrasada"], t["voce_criou"]),
                         ("2026-10-05", "10:00", "2026-10-05 10:00:00", True, True))
        t, = do_chefe  # sem horário: vence à meia-noite do dia seguinte; concluída não está atrasada
        self.assertEqual((t["hora"], t["vence_em"], t["atrasada"], t["concluida_por"]),
                         (None, "2026-10-01 00:00:00", False, "Chefe"))

    def test_pessoas_subtarefas_justificativas_e_avisos(self):
        self.assertEqual({(p["pessoa"], p["voce"], p["autonomia"]) for p in self.ler(self.bia, "tarefas_pessoas")},
                         {("Ana", False, False), ("Bia", True, True)})
        s, = self.ler(self.ana, "subtarefas")  # quem participa vê as subtarefas de todos
        self.assertEqual((s["titulo"], s["responsavel"], s["sua"], s["criada_por"], s["automatica"], s["atrasada"]),
                         ("Contar o estoque", "Bia", False, "Ana", False, False))  # sem hora: vence no fim do dia
        self.assertTrue(self.ler(self.bia, "subtarefas")[0]["sua"])
        j, = self.ler(self.ana, "tarefas_justificativas")
        self.assertEqual((j["id_subtarefa"], j["quem"], j["prazo"], j["texto"]),
                         (self.s1, "Bia", "2026-10-02", "Faltou a chave do depósito"))
        self.assertEqual(self.ler(self.chefe, "subtarefas"), [])
        self.assertEqual(self.ler(self.chefe, "tarefas_justificativas"), [])
        aviso, = self.ler(self.bia, "avisos_sino")
        self.assertEqual((aviso["tipo"], aviso["autor"], aviso["lida"], aviso["id_tarefa"]),
                         ("incluido", "Ana", False, self.t1))
        self.assertEqual(self.ler(self.ana, "avisos_sino"), [])
        self.sql("UPDATE notificacoes SET excluida_em = now()")
        self.assertEqual(self.ler(self.bia, "avisos_sino"), [])  # o aviso excluído do sino não volta

    def test_pelo_consultar_sql(self):
        linhas = self.consultar(self.bia, "SELECT t.titulo, s.responsavel, s.sua, t.atrasada, typeof(t.vence_em), "
                                          "typeof(t.prazo), typeof(s.concluida_em), j.texto, p.pessoa "
                                          "FROM tarefas t JOIN subtarefas s USING (id_tarefa) "
                                          "LEFT JOIN tarefas_justificativas j USING (id_subtarefa) "
                                          "JOIN tarefas_pessoas p ON p.id_tarefa = t.id_tarefa AND p.voce")
        self.assertEqual(linhas, [["Inventário", "Bia", True, True, "TIMESTAMP", "DATE", "TIMESTAMP",
                                   "Faltou a chave do depósito", "Bia"]])
        self.assertEqual(self.consultar(self.bia, "SELECT tipo, lida, year(criada_em) FROM avisos_sino"),
                         [["incluido", False, dt.date.today().year]])
        self.assertEqual(self.consultar(self.chefe, "SELECT COUNT(*) FROM subtarefas"), [[0]])


class TestCredito(Base):
    def serasa(self, n: int, cliente: int | None, nome: str) -> int:
        return self.sql("INSERT INTO credito_serasa (id_cliente, cliente, cnpj, emitido_em, arquivo_sha256, score, dados) "
                        "VALUES (%s, %s, '11222333000181', '2026-09-20 08:00', %s, %s, %s::jsonb) RETURNING id",
                        [cliente, nome, SHA(n), 500 + n, json.dumps({"anotacoes": []})])

    def capa(self, serasa: int, vendedor: int, cliente: int | None, por: dict, **mais) -> int:
        reanalise = cliente is not None
        campos = {"chave": str(uuid.uuid4()), "tipo": "reanalise" if reanalise else "cadastro", "id_cliente": cliente,
                  "cnpj": "11222333000181", "cliente": f"Cliente da capa {serasa}", "id_vendedor": vendedor,
                  "vendedor": NOMES.get(vendedor), "serasa_id": serasa, "porte": "D", "respostas": "{}", "pontos": 60,
                  "faixa": 2, "indicacao": "{}", "limite_sugerido": 1000, "limite_maximo": 1500,
                  "limite_antes": 800 if reanalise else None, "limite_concedido": 1200, "prazo_concedido": "07 DIAS",
                  "justificativa": "Bom histórico", "regra_versao": 1, "feita_por": por["id"],
                  "feita_por_nome": por["nome"], **mais}
        return self.sql(f"INSERT INTO credito_capas ({', '.join(campos)}) VALUES ({', '.join(['%s'] * len(campos))}) "
                        "RETURNING id", list(campos.values()))

    def reanalise(self, cliente: int, **mais) -> int:
        campos = {"chave": str(uuid.uuid4()), "id_cliente": cliente, "cliente": f"Cliente {cliente}", "limite_antes": 500,
                  "limite_pedido": 900, "limite_liberado": 800, "prazo_liberado": "14 DIAS", "justificativa": "Paga em dia",
                  "parecer": "indicado", "dados_ate": "2026-10-01 07:00", "retrato": "{}", "feita_por_nome": "Chefe",
                  **mais}
        return self.sql(f"INSERT INTO credito_reanalises ({', '.join(campos)}) "
                        f"VALUES ({', '.join(['%s'] * len(campos))}) RETURNING id", list(campos.values()))

    def setUp(self):
        super().setUp()
        self.s_c1, self.s_c2 = self.serasa(1, 1, "MERCADO DO JOAO"), self.serasa(2, 2, "PADARIA DA MARIA")
        self.s_novo, self.s_orfao = self.serasa(3, None, "EMPRESA NOVA"), self.serasa(4, None, "SEM CAPA")
        self.capa_es = self.capa(self.s_c1, ES, 1, self.chefe)            # do vendedor do ES
        self.capa_ba = self.capa(self.s_c2, BA, 2, self.chefe)            # do vendedor da BA
        self.capa_nova = self.capa(self.s_novo, BA, None, self.ana)       # cadastro novo da BA, registrado pela Ana
        self.capa(self.s_c1, ES, 1, self.chefe, excluida_em="2026-10-01")  # excluída: não aparece
        self.r1, self.r2 = self.reanalise(1), self.reanalise(2)
        self.reanalise(1, excluida_em="2026-10-01")

    def test_capas_dos_vendedores_do_acesso_e_as_que_a_pessoa_registrou(self):
        da_ana = self.ler(self.ana, "credito_capas", frozenset({ES}))
        self.assertEqual({c["id_capa"] for c in da_ana}, {self.capa_es, self.capa_nova})
        c = next(c for c in da_ana if c["id_capa"] == self.capa_es)
        self.assertEqual((c["tipo"], c["id_cliente"], c["vendedor"], c["limite_concedido"], c["feita_por"],
                          c["score_serasa"], c["id_serasa"]), ("reanalise", 1, "Rubens", 1200.0, "Chefe", 501, self.s_c1))
        todas = self.ler(self.chefe, "credito_capas")
        self.assertEqual({c["id_capa"] for c in todas}, {self.capa_es, self.capa_ba, self.capa_nova})
        self.assertEqual(self.ler(self.ana, "credito_capas", frozenset()), [dict(c) for c in da_ana
                                                                             if c["id_capa"] == self.capa_nova])
        self.assertIn("Reavaliação de Crédito", self.ler(self.bia, "credito_capas"))  # sem a página: só o motivo

    def test_serasa_e_reanalises_dos_clientes_do_acesso(self):
        # com o ES: o cliente 1 (da carteira dele) e o Serasa da capa que ela registrou; o da BA e o sem capa, não
        self.assertEqual({s["id_serasa"] for s in self.ler(self.ana, "credito_serasa", frozenset({ES}))},
                         {self.s_c1, self.s_novo})
        self.assertEqual({r["id_reanalise"] for r in self.ler(self.ana, "credito_reanalises", frozenset({ES}))},
                         {self.r1})
        # com a BA: o cliente 2 (carteira) e o 1 (tem título com o vendedor da BA), como na página
        self.assertEqual({r["id_reanalise"] for r in self.ler(self.ana, "credito_reanalises", frozenset({BA}))},
                         {self.r1, self.r2})
        self.assertEqual({s["id_serasa"] for s in self.ler(self.chefe, "credito_serasa")},
                         {self.s_c1, self.s_c2, self.s_novo, self.s_orfao})
        r = next(r for r in self.ler(self.chefe, "credito_reanalises") if r["id_reanalise"] == self.r2)
        self.assertEqual((r["id_cliente"], r["limite_liberado"], r["prazo_liberado"], r["parecer"], r["dados_ate"]),
                         (2, 800.0, "14 DIAS", "indicado", "2026-10-01 07:00:00"))

    def test_avalistas_sem_o_cpf_e_sem_os_dados_digitados(self):
        for tipo, garantidor, doc in (("pj", "FIADORA LTDA", "11222333000181"), ("pf", "JOSE DA SILVA", "12345678909")):
            self.sql("INSERT INTO credito_avalistas (chave, tipo, compradora, garantidor, garantidor_doc, dados, "
                     "feito_por_nome) VALUES (%s, %s, 'COMPRADORA SA', %s, %s, %s::jsonb, 'Chefe')",
                     [str(uuid.uuid4()), tipo, garantidor, doc, json.dumps({"cpf": doc, "endereco": "Rua A"})])
        contratos = {c["garantidor"]: c for c in self.ler(self.ana, "credito_avalistas", frozenset({ES}))}
        self.assertEqual(contratos["FIADORA LTDA"]["garantidor_cnpj"], "11222333000181")
        self.assertIsNone(contratos["JOSE DA SILVA"]["garantidor_cnpj"])
        self.assertNotIn("12345678909", json.dumps(contratos, ensure_ascii=False))
        self.assertNotIn("Rua A", json.dumps(contratos, ensure_ascii=False))

    def test_pelo_consultar_sql(self):
        linhas = self.consultar(self.chefe, "SELECT c.id_capa, c.limite_concedido, typeof(c.limite_antes), "
                                            "typeof(c.feita_em), typeof(c.editada_em), s.score, typeof(s.fundacao), "
                                            "k.cliente FROM credito_capas c JOIN credito_serasa s USING (id_serasa) "
                                            "LEFT JOIN clientes k ON k.id_cliente = c.id_cliente WHERE c.id_capa = "
                                            f"{self.capa_es}")
        self.assertEqual(linhas, [[self.capa_es, 1200.0, "DOUBLE", "TIMESTAMP", "TIMESTAMP", 501, "DATE",
                                   "MERCADO DO JOAO"]])
        self.assertEqual(self.consultar(self.ana, "SELECT id_cliente, limite_liberado, typeof(dados_ate), "
                                                  "typeof(feita_em) FROM credito_reanalises", frozenset({ES})),
                         [[1, 800.0, "TIMESTAMP", "TIMESTAMP"]])
        self.assertEqual(self.consultar(self.ana, "SELECT COUNT(*), COUNT(garantidor_cnpj) FROM credito_avalistas",
                                        frozenset({ES})), [[0, 0]])


class TestManejoEGestao(Base):
    def setUp(self):
        super().setUp()
        self.sql("INSERT INTO manejo_rodadas (mes, prazo) VALUES ('2026-10-01', '2026-10-02')")
        fatos = json.dumps({"dias_sem_compra": 45, "ultima_compra": "2026-08-21"})
        self.linhas = {}
        for cliente, vendedor in ((1, ES), (2, BA)):
            self.linhas[cliente] = self.sql(
                "INSERT INTO manejo_sugestoes (mes, id_cliente, cliente, sugestao, id_vendedor, vendedor, "
                "id_vendedor_entrada, entrou_em, retrato, fatos, dados_ate) VALUES ('2026-10-01', %s, %s, 'central', %s, "
                "%s, %s, '2026-10-01', %s::jsonb, %s::jsonb, '2026-10-01 07:00') RETURNING id",
                [cliente, f"Cliente {cliente}", vendedor, NOMES[vendedor], vendedor, fatos, fatos])
        self.sql("INSERT INTO manejo_eventos (sugestao, tipo, decisao, texto, retrato, criado_por_nome) VALUES "
                 "(%s, 'justificativa', 'manter', 'Volta a comprar na semana que vem', %s::jsonb, 'Ana')",
                 [self.linhas[1], json.dumps({"fora_do_prazo": True})])

    def test_manejo_so_dos_vendedores_do_acesso(self):
        linha, = self.ler(self.ana, "manejo_sugestoes", frozenset({ES}))
        self.assertEqual((linha["id_cliente"], linha["lista"], linha["situacao"], linha["mes"], linha["prazo_da_lista"],
                          linha["dias_sem_compra"], linha["ultima_compra"], linha["resposta"], linha["resposta_por"],
                          linha["resposta_fora_do_prazo"], linha["veredito"]),
                         (1, "central", "justificada", "2026-10-01", "2026-10-02", 45, "2026-08-21", "manter", "Ana",
                          True, None))
        todas = {x["id_cliente"]: x["situacao"] for x in self.ler(self.chefe, "manejo_sugestoes")}
        self.assertEqual(todas, {1: "justificada", 2: "sem_justificativa"})  # o prazo (02/10) já passou
        evento, = self.ler(self.ana, "manejo_eventos", frozenset({ES}))
        self.assertEqual((evento["id_sugestao"], evento["tipo"], evento["decisao"], evento["por"], evento["fora_do_prazo"]),
                         (self.linhas[1], "justificativa", "manter", "Ana", True))
        self.assertEqual(self.ler(self.ana, "manejo_eventos", frozenset({BA})), [])
        self.assertIn("Manejo da Base", self.ler(self.bia, "manejo_sugestoes"))

    def test_observacoes_e_areas(self):
        for vendedor, texto in ((ES, "Precisa visitar mais o interior"), (BA, "Subiu o mix")):
            self.sql("INSERT INTO gestao_eventos (id_vendedor, tipo, texto, criada_por_nome) VALUES (%s, 'nota', %s, "
                     "'Chefe')", [vendedor, texto])
        nota, = self.ler(self.bia, "gestao_observacoes", frozenset({BA}))
        self.assertEqual((nota["id_vendedor"], nota["texto"], nota["criada_por"]), (BA, "Subiu o mix", "Chefe"))
        self.assertEqual(len(self.ler(self.chefe, "gestao_observacoes")), 2)
        self.sql("DELETE FROM areas_atendimento")
        self.sql("INSERT INTO areas_atendimento (id_area, nome, dias) VALUES (5, 'ORLA', '{4,1}'), (6, 'SEM DIA', '{}')")
        self.assertEqual([(a["id_area"], a["area"], a["dias"]) for a in self.ler(self.bia, "areas_atendimento")],
                         [(5, "ORLA", "segunda, quinta"), (6, "SEM DIA", "")])

    def test_pelo_consultar_sql(self):
        linhas = self.consultar(self.chefe, "SELECT s.id_cliente, s.situacao, typeof(s.mes), typeof(s.ultima_compra), "
                                            "typeof(s.resposta_em), s.resposta_fora_do_prazo, e.decisao, "
                                            "s.fatos::JSON->>'dias_sem_compra' FROM manejo_sugestoes s "
                                            "LEFT JOIN manejo_eventos e USING (id_sugestao) ORDER BY 1")
        self.assertEqual(linhas, [[1, "justificada", "DATE", "DATE", "TIMESTAMP", True, "manter", "45"],
                                  [2, "sem_justificativa", "DATE", "DATE", "TIMESTAMP", None, None, "45"]])
        self.assertEqual(self.consultar(self.bia, "SELECT COUNT(*) FROM gestao_observacoes", frozenset({BA})), [[0]])
        self.assertTrue(self.consultar(self.bia, "SELECT COUNT(*) > 0, typeof(any_value(atualizada_em)) "
                                                 "FROM areas_atendimento")[0][0])


class TestAdministrador(Base):
    def test_so_o_administrador(self):
        for nome, (requisito, _, _) in TABELAS.items():
            if requisito == ADMIN:
                self.assertEqual(self.ler(self.ana, nome), f"a tabela {nome} só existe para o administrador")
                self.assertIsInstance(self.ler(self.chefe, nome), list)

    def test_usuarios_sem_senha(self):
        self.sql("UPDATE usuarios SET escopo = %s::jsonb, premiacoes = %s::jsonb, manejo = %s::jsonb WHERE id = %s",
                 [json.dumps({"modo": "equipes", "equipes": ["ES"]}), json.dumps({"abas": ["vendedores"],
                                                                                   "supervisores": []}),
                  json.dumps({"justifica": True}), self.ana["id"]])
        usuarios = {u["login"]: u for u in self.ler(self.chefe, "painel_usuarios")}
        self.assertEqual(set(usuarios), {"chefe", "ana", "bia"})
        ana = usuarios["ana"]
        self.assertEqual((ana["papel"], ana["ativo"], ana["vendedores_modo"], ana["vendedores_equipes"],
                          ana["premiacoes_abas"], ana["justifica_manejo"]),
                         ("visualizador", True, "equipes", "ES", "vendedores", True))
        self.assertEqual(ana["paginas"], "Assistente, Gestão, Reavaliação de Crédito, Manejo da Base")
        self.assertEqual((usuarios["chefe"]["paginas"], usuarios["chefe"]["vendedores_modo"]), ("todas", "todos"))
        self.assertEqual(usuarios["bia"]["vendedores_modo"], "nenhum")
        self.assertNotIn("senha", json.dumps(usuarios, ensure_ascii=False).lower())

    def test_regras_metas_aprovadas_e_uso(self):
        for nome, dados in (("sugestao", {"crescimento": {"ES": 0.1}}), ("sugestao", {"crescimento": {"ES": 0.12}}),
                            ("avalista", {"cpf": "12345678909"})):
            self.sql("INSERT INTO regras (nome, dados, salva_por_nome) VALUES (%s, %s::jsonb, 'Chefe')",
                     [nome, json.dumps(dados)])
        regras = self.ler(self.chefe, "painel_regras")
        sugestao = [r for r in regras if r["regra"] == "sugestao"]
        self.assertEqual([(r["atual"], r["dados"] and json.loads(r["dados"])) for r in sugestao],
                         [(True, {"crescimento": {"ES": 0.12}}), (False, None)])  # o conteúdo, só da versão em vigor
        avalista, = [r for r in regras if r["regra"] == "avalista"]
        self.assertEqual((avalista["atual"], avalista["dados"], avalista["salva_por"]), (True, None, "Chefe"))
        for aprovada, fat in ((True, 100000), (True, 110000)):
            self.sql("INSERT INTO metas_aprovadas (mes, id_vendedor, estado, aprovada, vendedor, meta_fat, meta_cli, "
                     "sugerida_fat, salva_por_nome) VALUES ('2026-11-01', %s, 'ES', %s, 'Rubens', %s, 80, 98000, 'Chefe')",
                     [ES, aprovada, fat])
        metas = self.ler(self.chefe, "metas_aprovadas")
        self.assertEqual([(m["mes"], m["em_vigor"], m["meta_faturamento"], m["sugerida_faturamento"]) for m in metas],
                         [("2026-11-01", True, 110000.0, 98000.0), ("2026-11-01", False, 100000.0, 98000.0)])
        self.sql("INSERT INTO assistente_perguntas (usuario, login, nome, pergunta, custo, segundos, passos) "
                 "VALUES (%s, 'ana', 'Ana', %s, 0.12345, 8.5, '[{}, {}]'::jsonb)", [self.ana["id"], "x" * 900])
        uso, = self.ler(self.chefe, "assistente_uso")
        self.assertEqual((uso["pessoa"], len(uso["pergunta"]), uso["custo_usd"], uso["consultas"]),
                         ("Ana", 500, 0.12345, 2))
        # e pelo consultar_sql: os tipos das colunas e o JSON das regras
        self.assertEqual(self.consultar(self.chefe, "SELECT regra, dados::JSON->'crescimento'->>'ES', typeof(salva_em) "
                                                    "FROM painel_regras WHERE atual AND regra = 'sugestao'"),
                         [["sugestao", "0.12", "TIMESTAMP"]])
        self.assertEqual(self.consultar(self.chefe, "SELECT typeof(mes), em_vigor, meta_faturamento, meta_clientes "
                                                    "FROM metas_aprovadas WHERE em_vigor"),
                         [["DATE", True, 110000.0, 80]])
        self.assertEqual(self.consultar(self.chefe, "SELECT pessoa, consultas, typeof(quando), typeof(custo_usd) "
                                                    "FROM assistente_uso"), [["Ana", 2, "TIMESTAMP", "DOUBLE"]])
        self.assertEqual(self.consultar(self.chefe, "SELECT COUNT(*) FROM sugestao_ajustes"), [[0]])


class TestNoAssistente(Base):
    """De ponta a ponta: a IA lê as tabelas com consultar_sql, junto com as do cache, e só lê."""

    def ferramentas(self, quem: dict, ids=None) -> Ferramentas:
        a = criar_assistente(Path(self._pasta.name), self.calc)
        tabelas, negadas = self.tabelas.extras(quem, quem["paginas"], lambda: ids)
        return Ferramentas(a.recorte(None), self.calc, a.cfg, None, extras=TabelasExtras(tabelas, negadas))

    def test_consulta_junta_com_o_cache_e_respeita_o_acesso(self):
        self.sql("INSERT INTO gestao_eventos (id_vendedor, tipo, texto, criada_por_nome) VALUES (%s, 'nota', "
                 "'Subiu o mix', 'Chefe')", [BA])
        f = self.ferramentas(self.bia, frozenset({BA}))
        r, p = f.executar("consultar_sql", {"sql": "SELECT v.vendedor, o.texto, o.criada_em IS NOT NULL "
                                                   "FROM gestao_observacoes o JOIN vendedores v USING (id_vendedor)",
                                            "objetivo": "t"})
        self.assertIsNone(p["erro"])
        self.assertEqual(r["linhas"], [["Thais", "Subiu o mix", True]])
        _, p = f.executar("consultar_sql", {"sql": "SELECT * FROM painel_usuarios", "objetivo": "t"})
        self.assertEqual(p["erro"], "a tabela painel_usuarios só existe para o administrador")
        _, p = f.executar("consultar_sql", {"sql": "SELECT * FROM credito_capas", "objetivo": "t"})
        self.assertEqual(p["erro"], "a tabela credito_capas só existe para quem tem a página Reavaliação de Crédito")
        _, p = f.executar("consultar_sql", {"sql": "SELECT senha FROM usuarios", "objetivo": "t"})
        self.assertTrue(p["erro"])  # a tabela do banco não existe para a IA
        # as datas chegam com o tipo certo, para as contas da IA
        r, p = self.ferramentas(self.chefe).executar("consultar_sql", {
            "sql": "SELECT typeof(criado_em), COUNT(*) FROM painel_usuarios GROUP BY 1", "objetivo": "t"})
        self.assertEqual((p["erro"], r["linhas"]), (None, [["TIMESTAMP", 3]]))

    def test_nomes_nao_batem_com_os_do_recorte_e_a_leitura_nao_grava(self):
        a = criar_assistente(Path(self._pasta.name), self.calc)
        do_recorte = {r[0] for r in a.recorte(None, credito=True).cursor().execute("SHOW TABLES").fetchall()}
        self.assertFalse(do_recorte & set(TABELAS))
        self.tabelas._apaga = lambda con, usuario, ids: con.execute("DELETE FROM usuarios")
        with self.assertRaises(Exception) as erro:
            self.tabelas._carregar("_apaga", self.chefe, lambda: None)
        self.assertEqual(type(erro.exception).__name__, "ReadOnlySqlTransaction")
        self.assertEqual(self.contar("usuarios"), 3)


if __name__ == "__main__":
    unittest.main()
