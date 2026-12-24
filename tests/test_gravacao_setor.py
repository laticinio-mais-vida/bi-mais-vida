"""Troca de setor do Custo Pessoal (bi/gravacao_setor.py): o que fica só no BI e o que vai ao ERP, quem pode, as
conferências do pedido (o antes, a pessoa nos extratos, um por pessoa, o setor do ERP), a ordem que vai no sinal (junto
com as do crédito), os resultados do coletor e o caminho inteiro com o coletor de verdade e um ERP falso.

Usa o cache sintético de tests/apoio.py com funcionários e setores do ERP, e o banco de teste (BI_TESTE_POSTGRES).
"""
from __future__ import annotations

import configparser
import datetime as dt
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from bi import coletor, fb, fb_gravacao
from bi.gravacao_setor import MUDOU, SEM_DADOS_DO_ERP, SO_NO_BI, ConfigCustoPessoal, TrocasDeSetor
from bi.gravacao import EXPIRA
from bi.ordem_gravacao import conferir
from bi.sincronizacao import Sincronizacao
from tests.apoio import BaseBanco, criar_calc
from tests.test_fb_gravacao import BancoFalso

CHAVE = "chave-de-teste"
INICIO = dt.datetime(2026, 10, 1, 9, 0).astimezone()
ANA, BRUNO, CARLA, DIEGO, EVA = "12345678901", "11122233344", "55566677788", "99988877766", "44455566677"
# Ana e Bruno: Laticínio, um cadastro ativo cada; Carla: Laticínio com dois cadastros ativos; Diego: Laticínio sem
# cadastro ativo; Eva: Transportadora (outro CNPJ)
FUNCIONARIOS = [(900, ANA, 1, 5), (901, BRUNO, 5, 7), (902, CARLA, 1, 5), (903, CARLA, 5, 5)]
TODOS_TIPOS = ["limite_prazo", "setor_funcionario"]


def iso(momento: dt.datetime) -> str:
    return momento.astimezone().replace(tzinfo=None).isoformat(timespec="seconds")


class Base(BaseBanco):
    relogio_de_verdade = False

    def setUp(self):
        super().setUp()
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        self.calc = self.criar_cache()
        self.agora = INICIO
        relogio = None if self.relogio_de_verdade else (lambda: self.agora)
        self.config = ConfigCustoPessoal(self.banco)
        self.trocas = TrocasDeSetor(self.banco, self.calc.cache, self.config, CHAVE, ativo=True, agora=relogio)
        self.sinc = Sincronizacao(self.banco, self.calc.cache, vps=True, agora=relogio)
        self.sinc.trocas_setor = self.trocas
        self.admin = self.usuario("chefe", "admin")
        self.stiven = self.usuario("stiven")
        self.rita = self.usuario("rita")
        self.config.salvar({"gravar_erp": [self.stiven["id"]]}, self.admin)
        self.extratos()

    def criar_cache(self):
        return criar_calc(self.pasta, funcionarios_erp=FUNCIONARIOS)

    def tearDown(self):
        self.calc.cache._con.close()
        self._tmp.cleanup()
        super().tearDown()

    def usuario(self, login: str, papel: str = "visualizador", paginas=("custo_pessoal",)) -> dict:
        id_ = self.criar_usuario(login, papel, None if papel == "admin" else list(paginas))
        return {"id": id_, "login": login, "nome": login.title(), "papel": papel, "paginas": list(paginas)}

    def extratos(self):
        pessoa = lambda cpf, nome: {"cpf": cpf, "nome": nome, "pro_labore": False}  # noqa: E731
        with self.banco.conexao() as con:
            for doc, pessoas in (("96845748000164", [pessoa(ANA, "ANA"), pessoa(CARLA, "CARLA"), pessoa(DIEGO, "DIEGO")]),
                                 ("96845748000598", [pessoa(BRUNO, "BRUNO")]),
                                 ("11222333000181", [pessoa(EVA, "EVA")])):
                con.execute("INSERT INTO rh_extratos (competencia, documento, empresa, arquivo_sha256, dados) VALUES "
                            "('2026-11-01', %s, 'X', 'x', %s::jsonb)", [doc, json.dumps({"pessoas": pessoas})])
            for cpf, nome, setor in ((ANA, "ANA", "MANUTENCAO"), (BRUNO, "BRUNO", "ALMOXARIFADO"),
                                     (CARLA, "CARLA", "MANUTENCAO"), (EVA, "EVA", "MOTORISTAS")):
                con.execute("INSERT INTO rh_cadastro (cpf, nome, setor, grupo) VALUES (%s, %s, %s, 'FABRICA')",
                            [cpf, nome, setor])

    def passar(self, segundos: float) -> None:
        self.agora += dt.timedelta(seconds=segundos)

    def sinal(self, ligada=True, resultados=(), tipos=TODOS_TIPOS) -> list[dict]:
        corpo = {"agenda": "às 07:00"}
        if ligada is not None:
            corpo["gravacao"] = {"ligada": ligada, "tipos": tipos, "resultados": list(resultados)}
        return self.sinc.sinal(corpo)["gravacoes"]

    def trocar(self, cpf=ANA, novo="ALMOXARIFADO", antes="MANUTENCAO", campo="setor", quem=None) -> dict:
        return self.trocas.pedir(quem or self.stiven, [{"cpf": cpf, "campo": campo, "antes": antes, "novo": novo}])

    def resultado(self, ordem: dict, resultado: str, **mais) -> dict:
        return {"id": ordem["id"], "pedida_em": ordem["pedida_em"], "resultado": resultado, "em": iso(self.agora), **mais}

    def cadastro(self, cpf=ANA) -> tuple:
        with self.banco.conexao() as con:
            return con.execute("SELECT setor, grupo FROM rh_cadastro WHERE cpf = %s", [cpf]).fetchone()

    def trocas_de(self, cpf=ANA) -> list[tuple]:
        with self.banco.conexao() as con:
            return con.execute("SELECT campo, antes, novo, destino, situacao, id_funcionario, id_setor_antes, "
                               "id_setor_novo, codigo, pedido_por_nome FROM rh_trocas_setor WHERE cpf = %s ORDER BY id",
                               [cpf]).fetchall()


class TestPagina(Base):
    def test_quem_vai_para_o_erp_e_quem_fica_no_bi(self):
        self.sinal()
        p = self.trocas.para_a_pagina(self.stiven)
        self.assertEqual((p["pode_erp"], p["indisponivel"]), (True, None))
        self.assertEqual(p["setores_erp"], ["ALMOXARIFADO", "MANUTENCAO", "PRODUCAO"])  # sem os "NAO USAR"
        self.assertEqual(p["pessoas"][ANA], {"destino": "erp", "id_setor": 5, "setor": "MANUTENCAO"})
        self.assertEqual(p["pessoas"][BRUNO]["setor"], "ALMOXARIFADO")
        self.assertEqual(p["pessoas"][CARLA], {"destino": "bi", "motivo": SO_NO_BI["varios"]})
        self.assertEqual(p["pessoas"][DIEGO], {"destino": "bi", "motivo": SO_NO_BI["sem_cadastro"]})
        self.assertNotIn(EVA, p["pessoas"])  # outra empresa: a página usa so_no_bi
        self.assertFalse(self.trocas.para_a_pagina(self.rita)["pode_erp"])

    def test_quem_pode_gravar_no_erp(self):
        sem_pagina = self.usuario("caio", paginas=("metas",))
        self.config.salvar({"gravar_erp": [self.stiven["id"], sem_pagina["id"]]}, self.admin)
        self.assertTrue(self.trocas.pode(self.stiven))
        self.assertFalse(self.trocas.pode(self.rita))
        self.assertFalse(self.trocas.pode(sem_pagina))
        self.assertFalse(self.trocas.pode(self.admin))  # nem o administrador vem marcado
        with self.assertRaises(ValueError):
            self.config.salvar({"gravar_erp": ["x"]}, self.admin)

    def test_coletor_sem_sinal_ou_antigo(self):
        self.assertIn("ainda não deu sinal", self.trocas.para_a_pagina(self.stiven)["indisponivel"])
        self.sinal(tipos=["limite_prazo"])
        self.assertIn("falta atualizar", self.trocas.para_a_pagina(self.stiven)["indisponivel"])
        self.sinal(ligada=False)
        self.assertIn("desligada", self.trocas.para_a_pagina(self.stiven)["indisponivel"])
        self.sinal()
        self.passar(121)
        self.assertIn("não dá sinal", self.trocas.para_a_pagina(self.stiven)["indisponivel"])


class TestPedido(Base):
    def setUp(self):
        super().setUp()
        self.sinal()

    def test_setor_da_laticinio_vira_pedido_e_o_bi_espera(self):
        self.assertEqual(self.trocar(), {"feitos": 0, "no_erp": 1})
        self.assertEqual(self.cadastro(), ("MANUTENCAO", "FABRICA"))  # o BI só muda quando o coletor confirma
        self.assertEqual(self.trocas_de(), [("setor", "MANUTENCAO", "ALMOXARIFADO", "erp", "aguardando", 900, 5, 7, None,
                                             "Stiven")])
        ordem, = self.sinal()
        o = conferir(CHAVE, ordem, agora=self.agora.timestamp())
        self.assertEqual((o["tipo"], o["funcionario"], o["cpf"], o["setor_antes"], o["setor"], o["setor_nome"]),
                         ("setor_funcionario", 900, ANA, 5, 7, "ALMOXARIFADO"))
        self.assertEqual(self.trocas.para_a_pagina(self.stiven)["pessoas"][ANA]["ultimas"]["setor"]["situacao"],
                         "aguardando")

    def test_aba_e_outras_empresas_mudam_no_bi_na_hora(self):
        r = self.trocas.pedir(self.rita, [  # sem a permissão do ERP: o que fica no BI passa
            {"cpf": ANA, "campo": "grupo", "antes": "FABRICA", "novo": "ADMINISTRATIVO"},
            {"cpf": EVA, "campo": "setor", "antes": "MOTORISTAS", "novo": "OFICINA"},
            {"cpf": CARLA, "campo": "setor", "antes": "MANUTENCAO", "novo": "Setor novo"}])
        self.assertEqual(r, {"feitos": 3, "no_erp": 0})
        self.assertEqual(self.cadastro(ANA), ("MANUTENCAO", "ADMINISTRATIVO"))
        self.assertEqual(self.cadastro(EVA), ("OFICINA", "FABRICA"))
        self.assertEqual(self.cadastro(CARLA), ("Setor novo", "FABRICA"))
        self.assertEqual(self.trocas_de(EVA), [("setor", "MOTORISTAS", "OFICINA", "bi", "feito", None, None, None, None,
                                                "Rita")])
        self.assertEqual(self.sinal(), [])  # nada vai ao coletor

    def test_sem_permissao_nao_pede_nada_ao_erp(self):
        with self.assertRaises(PermissionError):
            self.trocar(quem=self.rita)
        with self.assertRaises(PermissionError):  # um item que não passa não deixa gravar os outros
            self.trocas.pedir(self.rita, [{"cpf": EVA, "campo": "setor", "antes": "MOTORISTAS", "novo": "OFICINA"},
                                          {"cpf": ANA, "campo": "setor", "antes": "MANUTENCAO", "novo": "PRODUCAO"}])
        self.assertEqual(self.cadastro(EVA), ("MOTORISTAS", "FABRICA"))
        self.assertEqual(self.trocas_de(EVA), [])

    def test_conferencias(self):
        casos = [
            ({"antes": "PORTARIA"}, MUDOU),                               # o cadastro mudou enquanto conferia
            ({"novo": "LABORATORIO"}, "setores que existem no Magis"),    # não existe no ERP
            ({"novo": "NAO USAR SETOR PADRAO"}, "setores que existem no Magis"),
            ({"cpf": "10101010101"}, "nenhum extrato"),
            ({"cpf": "123"}, "CPF inválido"),
            ({"novo": "  "}, "escolha o novo setor"),
            ({"campo": "cargo"}, "troca inválida"),
        ]
        for campos, msg in casos:
            with self.subTest(**campos), self.assertRaises(ValueError) as e:
                self.trocar(**campos)
            self.assertIn(msg, str(e.exception))
        self.assertEqual(self.trocas_de(), [])
        self.assertEqual(self.trocar(novo="MANUTENCAO"), {"feitos": 0, "no_erp": 0})  # igual: nada a fazer

    def test_uma_troca_em_andamento_por_pessoa(self):
        self.trocar()
        with self.assertRaises(ValueError) as e:
            self.trocar(novo="PRODUCAO")
        self.assertIn("em andamento", str(e.exception))

    def test_coletor_que_nao_pode_atender(self):
        self.sinal(ligada=False)
        with self.assertRaises(ValueError) as e:
            self.trocar()
        self.assertIn("desligada no coletor", str(e.exception))
        self.assertEqual(self.trocas_de(), [])


class TestResultados(Base):
    def setUp(self):
        super().setUp()
        self.sinal()
        self.trocar()
        self.ordem, = self.sinal()

    def test_gravado_muda_o_bi_e_a_pagina_mostra_o_novo_setor(self):
        self.passar(5)
        self.assertEqual(self.sinal(resultados=[self.resultado(self.ordem, "gravado", setor_lido=5,
                                                               setor_lido_nome="MANUTENCAO")]), [])
        self.assertEqual(self.cadastro(), ("ALMOXARIFADO", "FABRICA"))
        p = self.trocas.para_a_pagina(self.stiven)["pessoas"][ANA]
        self.assertEqual((p["id_setor"], p["setor"], p["ultimas"]["setor"]["situacao"]), (7, "ALMOXARIFADO", "gravado"))
        # a troca seguinte parte do setor gravado, mesmo antes da próxima leitura do ERP
        self.trocar(novo="PRODUCAO", antes="ALMOXARIFADO")
        o = conferir(CHAVE, self.sinal()[0], agora=self.agora.timestamp())
        self.assertEqual((o["setor_antes"], o["setor"]), (7, 11))

    def test_recusado_deixa_o_bi_como_estava(self):
        self.sinal(resultados=[self.resultado(self.ordem, "recusado", codigo="mudou", motivo="o setor no ERP mudou",
                                              setor_lido=11, setor_lido_nome="PRODUCAO")])
        self.assertEqual(self.cadastro(), ("MANUTENCAO", "FABRICA"))
        p = self.trocas.para_a_pagina(self.stiven)["pessoas"][ANA]
        self.assertEqual((p["setor"], p["ultimas"]["setor"]["codigo"]), ("PRODUCAO", "mudou"))

    def test_resultado_de_um_pedido_do_credito_nao_cai_aqui(self):
        outro = {**self.ordem, "pedida_em": self.ordem["pedida_em"] + 1}  # mesmo número, outra hora
        self.sinal(resultados=[self.resultado(outro, "gravado")])
        self.assertEqual(self.trocas_de()[0][4], "aguardando")

    def test_em_uso_e_depois_expira(self):
        self.sinal(resultados=[self.resultado(self.ordem, "ocupado", motivo="em uso")])
        self.passar(EXPIRA + 1)
        self.assertEqual(self.sinal(), [])
        with self.banco.conexao() as con:
            r = con.execute("SELECT situacao, tentativas, erro FROM rh_trocas_setor").fetchone()
        self.assertEqual(r[:2], ("expirado", 1))
        self.assertIn("nada foi gravado", r[2])
        self.assertEqual(self.cadastro(), ("MANUTENCAO", "FABRICA"))

    def test_coletor_antigo_nao_recebe_a_ordem(self):
        self.assertEqual(self.sinal(tipos=["limite_prazo"]), [])


class TestCacheSemFuncionarios(Base):
    def criar_cache(self):
        return criar_calc(self.pasta, funcionarios=False)

    def test_laticinio_nao_troca_o_setor_e_as_outras_seguem(self):
        self.sinal()
        p = self.trocas.para_a_pagina(self.stiven)
        self.assertEqual((p["indisponivel"], p["pessoas"][ANA]), (SEM_DADOS_DO_ERP,
                                                                  {"destino": "erp", "indisponivel": SEM_DADOS_DO_ERP}))
        with self.assertRaises(ValueError):
            self.trocar()
        self.assertEqual(self.trocar(cpf=EVA, antes="MOTORISTAS", novo="OFICINA"), {"feitos": 1, "no_erp": 0})


class TestComOColetorDeVerdade(Base):
    """Do clique ao cadastro: o site, o coletor de verdade (as ordens do laço e o processo que grava) e o banco falso de
    tests/test_fb_gravacao.py no lugar do Firebird."""

    relogio_de_verdade = True

    def setUp(self):
        super().setUp()
        self.erp = BancoFalso({}, {}, {900: [5, "123.456.789-01", 0]},
                              {5: "MANUTENCAO", 7: "ALMOXARIFADO", 11: "PRODUCAO"})
        self.ini = configparser.ConfigParser(interpolation=None)
        self.ini.read_dict({"banco": {"arquivo": r"D:\Dados\ERP.GDB", "host": "10.0.0.5", "usuario": "SYSDBA", "senha": "x"},
                            "publicacao": {"modo": "coletor", "enviar_para": "https://bi.exemplo", "chave": CHAVE},
                            "coletor": {"horarios": "07:00"}, "gravacao": {"ligada": "sim"}})

        def processo(comando, input, stdout, timeout):
            return SimpleNamespace(stdout=json.dumps(coletor.gravar(self.ini, input.decode("utf-8"))).encode("utf-8"))

        for troca in (mock.patch.object(fb, "_api_carregada", True),
                      mock.patch.object(fb_gravacao.fdb, "connect", side_effect=lambda **k: self.erp),
                      mock.patch.object(coletor.subprocess, "run", processo)):
            troca.start()
            self.addCleanup(troca.stop)
        self.do_laco = coletor._Gravacoes(self.pasta, ["python", "coletor.py", "--gravar"])

    def volta_do_laco(self) -> bool:
        resposta = self.sinc.sinal({"agenda": "às 07:00", "gravacao": self.do_laco.para_o_sinal(self.ini)})
        return self.do_laco.atender(self.ini, resposta)

    def test_do_clique_ao_cadastro_do_erp(self):
        self.assertFalse(self.volta_do_laco())
        self.trocar()
        self.assertTrue(self.volta_do_laco())
        self.assertEqual(self.erp.funcionarios[900][0], 7)
        self.assertEqual([p for sql, p in self.erp.executados if sql is fb_gravacao.GRAVAR_SETOR], [(7, 900)])
        self.assertFalse(self.volta_do_laco())  # o resultado vai no sinal seguinte
        self.assertEqual(self.cadastro(), ("ALMOXARIFADO", "FABRICA"))
        self.assertEqual(self.trocas_de()[0][4], "gravado")
        self.assertFalse(self.volta_do_laco())
        self.assertEqual(len([1 for sql, _ in self.erp.executados if sql is fb_gravacao.GRAVAR_SETOR]), 1)

    def test_setor_mudado_no_erp_e_recusado(self):
        self.volta_do_laco()
        self.erp.funcionarios[900][0] = 11  # alguém mudou no Magis depois da última leitura
        self.trocar()
        self.volta_do_laco()
        self.volta_do_laco()
        self.assertEqual(self.erp.funcionarios[900][0], 11)
        self.assertEqual(self.cadastro(), ("MANUTENCAO", "FABRICA"))
        t = self.trocas_de()[0]
        self.assertEqual((t[4], t[8]), ("recusado", "mudou"))
        self.assertEqual(self.trocas.para_a_pagina(self.stiven)["pessoas"][ANA]["setor"], "PRODUCAO")

    def test_gravacao_desligada_no_coletor(self):
        self.volta_do_laco()
        self.trocar()
        self.ini["gravacao"]["ligada"] = "nao"
        self.volta_do_laco()
        self.volta_do_laco()
        self.assertEqual(self.erp.executados, [])
        self.assertEqual(self.trocas_de()[0][4:9:4], ("recusado", "desligada"))
