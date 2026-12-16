"""Coletor (bi/coletor.py): a agenda, a batida (extrair na hora marcada, enviar o que o site não tem, esperar depois de
uma falha), o laço, o teste de conexão, a medição e o SQL das permissões.

Não precisa do Firebird nem da internet: o ERP é um falso no lugar de bi.fb.BancoSomenteLeitura, e o site é o
recebimento de verdade (bi/publicacao.py Recebimento) numa pasta à parte, com a assinatura conferida como no VPS.
"""
from __future__ import annotations

import ast
import configparser
import datetime as dt
import gc
import hashlib
import io
import json
import logging
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from bi import coletor, fb
from bi.cache import TABELAS_ERP, Cache
from bi.coletor import Agenda, ConfigInvalida, Estado
from bi.publicacao import Envio, Recebimento, assinar
from tests.apoio import BA, ES, criar_calc

D, T = dt.date, dt.datetime
CHAVE = "chave-de-teste"
SEG = T(2026, 12, 14)  # uma segunda-feira


def config(**coletor_) -> configparser.ConfigParser:
    ini = configparser.ConfigParser(interpolation=None)
    ini.read_dict({
        "banco": {"arquivo": r"D:\Dados\ERP.GDB", "host": "10.0.0.5", "usuario": "BI_LEITURA", "senha": "100%segura"},
        "cache": {"arquivo": "dados/cache.duckdb", "inicio": "2026-01-01"},
        "publicacao": {"modo": "coletor", "enviar_para": "https://bi.exemplo", "chave": CHAVE},
        "coletor": {"horarios": "06:30, 12:30, 19:00", "dias": "seg-sab", **coletor_}})
    return ini


class ErpFalso:
    """No lugar de bi.fb.BancoSomenteLeitura: o cadastro de clientes que o teste puser, e vazio no resto. Como a
    conexão de verdade, passa todo SQL pela trava (bi.fb.conferir_select) antes de responder, e guarda o que recebeu."""
    clientes: list = []   # (id, nome, vendedor)
    detalhes: list = []   # (id, razão, cidade, UF, id da área, área, id do segmento, segmento, inativo, cadastro)
    falhar: Exception | None = None  # ao conectar
    sem_grant: tuple = ()  # tabelas que o usuário não pode ler
    escrita: list = []    # linhas de RDB$USER_PRIVILEGES com permissão de gravação
    somente_leitura = 1   # o que o banco diz da transação (MON$READ_ONLY)
    conexoes = 0
    isolamentos: list = []
    sqls: list = []       # todo SQL que chegou ao "banco"

    @classmethod
    def zerar(cls):
        cls.clientes, cls.detalhes, cls.falhar, cls.sem_grant, cls.escrita = [], [], None, (), []
        cls.conexoes, cls.isolamentos, cls.sqls, cls.somente_leitura = 0, [], [], 1

    def __init__(self, *a, **k):
        type(self).conexoes += 1
        type(self).isolamentos.append(k.get("isolamento"))
        self.isolamento = k.get("isolamento")
        self.usuario = a[1] if len(a) > 1 else "BI_LEITURA"
        if self.falhar:
            raise self.falhar

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def consulta(self, sql, params=()):
        fb.conferir_select(sql)
        type(self).sqls.append(sql)
        if sql.startswith("SELECT ID_CLIENTE, NOME"):
            return list(self.clientes)
        if sql.startswith("SELECT c.ID_CLIENTE, c.RAZAOSOCIAL"):
            return list(self.detalhes)
        if sql.startswith("SELECT CURRENT_USER"):
            return [(self.usuario.upper(), T(2026, 12, 14, 12, 0))]
        if "MON$READ_ONLY" in sql:
            return [(self.somente_leitura,)]
        if "ENGINE_VERSION" in sql:
            return [("2.1.7",)]
        if sql.startswith("SELECT FIRST 1 * FROM "):
            tabela = sql.split()[-1]
            if tabela in self.sem_grant:
                raise RuntimeError(f"no permission for read/select access to TABLE {tabela}")
            return [(1,)]
        if "RDB$USER_PRIVILEGES" in sql:
            return list(self.escrita)
        if "RDB$OWNER_NAME" in sql:
            return [(0,)]
        if "MON$DATABASE" in sql:
            return [(10, 20, 20, 30 + type(self).conexoes)]
        return []


def detalhe(id_, uf="ES", area="ROTA 1", segmento="MERCADO", inativo=0):
    return (id_, f"RAZAO {id_}", "SERRA", uf, 1, area, 1, segmento, inativo, D(2020, 1, 1))


class SiteFalso:
    """O recebimento de verdade, numa pasta à parte: confere a assinatura e o cache como o VPS faz."""

    def __init__(self, pasta: Path, chave: str = CHAVE):
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": "cache.duckdb"}, "banco": {"arquivo": "nao-existe.gdb"},
                       "publicacao": {"chave": chave}})
        pasta.mkdir(parents=True, exist_ok=True)
        self.cache = Cache(ini, pasta)
        self.planilha = pasta / "METAS.xlsx"
        self.planilha.write_bytes(b"a planilha que o site ja tinha")
        self.recebimento = Recebimento(ini, self.cache, {"metas": SimpleNamespace(arquivo=self.planilha,
                                                                                  leitor=lambda caminho: None)})
        self.pacotes: list[list[str]] = []
        self.fora_do_ar = False

    def post(self, envio: Envio, corpo: bytes) -> dict:
        """No lugar de Envio._post: o que o servidor faria com o pedido."""
        if self.fora_do_ar:
            raise RuntimeError("sem conexão com o site")
        self.pacotes.append(zipfile.ZipFile(io.BytesIO(corpo)).namelist())
        data = str(int(time.time()))
        return self.recebimento.receber(io.BytesIO(corpo), len(corpo), data,
                                        assinar(envio.chave, data, hashlib.sha256(corpo).hexdigest()))

    def fechar(self):
        if self.cache._con is not None:
            self.cache._con.close()


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.pasta = Path(self._tmp.name) / "coletor"
        self.pasta.mkdir()
        self.site = SiteFalso(Path(self._tmp.name) / "site")
        ErpFalso.zerar()
        self.ini = config()
        for troca in (mock.patch("bi.fb.BancoSomenteLeitura", ErpFalso),
                      mock.patch.object(Envio, "_post", lambda envio, corpo: self.site.post(envio, corpo))):
            troca.start()
            self.addCleanup(troca.stop)
        logging.disable(logging.CRITICAL)  # as falhas ensaiadas escrevem o erro inteiro no log
        self.addCleanup(logging.disable, logging.NOTSET)

    def tearDown(self):
        self.site.fechar()
        gc.collect()  # solta os caches que as batidas abriram, para a pasta poder ser apagada no Windows
        self._tmp.cleanup()

    def batida(self, hora: str, **k) -> int:
        h, m = hora.split(":")
        return coletor.batida(self.ini, self.pasta, agora=SEG.replace(hour=int(h), minute=int(m)), **k)

    def estado(self) -> dict:
        return Estado(self.pasta / "dados" / "coletor_estado.json").dados

    def semente(self, vigencias, retratos):
        """O cache.duckdb do PC, com o histórico da carteira, na pasta dados do coletor."""
        origem = Path(self._tmp.name) / "pc"
        origem.mkdir()
        calc = criar_calc(origem, vigencias=vigencias, retratos=retratos)
        calc.cache._con.close()
        (self.pasta / "dados").mkdir(exist_ok=True)
        shutil.copy(origem / "cache.duckdb", self.pasta / "dados" / "cache.duckdb")


class TestAgenda(unittest.TestCase):
    def agenda(self, **k) -> Agenda:
        return Agenda.do_ini(config(**k))

    def test_horarios_do_dia(self):
        a = self.agenda()
        self.assertEqual(a.horarios, (dt.time(6, 30), dt.time(12, 30), dt.time(19, 0)))
        self.assertEqual(a.dias, frozenset(range(6)))  # seg-sab
        self.assertEqual(a.marco(SEG.replace(hour=12, minute=29)), SEG.replace(hour=6, minute=30))
        self.assertEqual(a.marco(SEG.replace(hour=12, minute=30)), SEG.replace(hour=12, minute=30))
        self.assertEqual(a.proximo(SEG.replace(hour=12, minute=30)), SEG.replace(hour=19))
        # segunda cedo: o último horário foi o de sábado à noite (domingo não entra)
        self.assertEqual(a.marco(SEG.replace(hour=5)), T(2026, 12, 12, 19, 0))
        self.assertEqual(a.proximo(T(2026, 12, 12, 19, 0)), SEG.replace(hour=6, minute=30))

    def test_intervalo_dentro_da_faixa(self):
        a = self.agenda(horarios="", intervalo_min="120", entre="07:00-19:00", dias="seg, qua, sex")
        self.assertEqual(a.marco(SEG.replace(hour=10, minute=59)), SEG.replace(hour=9))
        self.assertEqual(a.marco(SEG.replace(hour=23)), SEG.replace(hour=19))  # 19:00 ainda entra
        self.assertEqual(a.proximo(SEG.replace(hour=19)), T(2026, 12, 16, 7, 0))  # terça não: quarta
        self.assertEqual(a.marco(SEG.replace(hour=6)), T(2026, 12, 11, 19, 0))  # antes da faixa: a sexta
        self.assertIn("a cada 120 min", a.descricao())

    def test_dias(self):
        self.assertEqual(self.agenda(dias="todos").dias, frozenset(range(7)))
        self.assertEqual(self.agenda(dias="sab-seg").dias, frozenset({5, 6, 0}))  # a faixa passa pelo domingo
        self.assertEqual(self.agenda(dias="SEG, Qui").dias, frozenset({0, 3}))

    def test_config_errada_diz_o_que_corrigir(self):
        for errado, trecho in (({"horarios": ""}, "horarios"), ({"intervalo_min": "60"}, "um dos dois"),
                               ({"horarios": "6h30"}, "06:30"), ({"dias": "segunda"}, "seg, ter"),
                               ({"horarios": "", "intervalo_min": "5"}, "mínimo"),
                               ({"horarios": "", "intervalo_min": "dez"}, "minutos"),
                               ({"tempo_maximo_min": "1"}, "5 a 120"),
                               ({"horarios": "", "intervalo_min": "60", "entre": "19:00-07:00"}, "antes do fim")):
            with self.subTest(errado=errado), self.assertRaises(ConfigInvalida) as c:
                self.agenda(**errado)
            self.assertIn(trecho, str(c.exception))

    def test_hora_de_extrair(self):
        a, meio_dia = self.agenda(), SEG.replace(hour=12, minute=31)
        self.assertTrue(coletor.hora_de_extrair(a, {}, meio_dia))
        self.assertTrue(coletor.hora_de_extrair(a, {"atendido": "2026-12-14T06:30:00"}, meio_dia))
        self.assertFalse(coletor.hora_de_extrair(a, {"atendido": "2026-12-14T12:30:00"}, meio_dia))
        # na espera depois de uma falha, nem com o horário vencido
        espera = {"atendido": "2026-12-14T06:30:00", "extracao_proxima": "2026-12-14T12:41:00"}
        self.assertFalse(coletor.hora_de_extrair(a, espera, meio_dia))
        self.assertTrue(coletor.hora_de_extrair(a, espera, SEG.replace(hour=12, minute=41)))

    def test_hora_de_enviar(self):
        agora = SEG.replace(hour=12)
        self.assertFalse(coletor.hora_de_enviar({}, agora))  # a semente do PC não é enviada
        self.assertFalse(coletor.hora_de_enviar({"cache": "a", "enviado": "a"}, agora))
        self.assertTrue(coletor.hora_de_enviar({"cache": "b", "enviado": "a"}, agora))
        self.assertFalse(coletor.hora_de_enviar({"cache": "b", "enviado": "a", "envio_proxima": "2026-12-14T12:02:00"},
                                                agora))


class TestConfig(unittest.TestCase):
    def test_completa_passa(self):
        self.assertEqual(coletor.conferir_config(config()), [])

    def test_o_que_impede(self):
        def com(secao, chave, valor):
            ini = config()
            ini.set(secao, chave, valor)
            return " ".join(coletor.conferir_config(ini))

        # o administrador do banco é aceito (decisão do usuário e do TI em 15/12/2026): o teste de conexão avisa
        self.assertEqual(com("banco", "usuario", "SYSDBA"), "")
        self.assertIn("modo = coletor", com("publicacao", "modo", "local"))
        self.assertIn("https://", com("publicacao", "enviar_para", "http://bi.exemplo"))  # sem criptografia, não
        self.assertEqual(com("publicacao", "enviar_para", "http://127.0.0.1:8061"), "")  # o ensaio na própria máquina
        self.assertIn("chave", com("publicacao", "chave", ""))
        self.assertIn("host", com("banco", "host", ""))
        self.assertIn("senha", com("banco", "senha", ""))
        self.assertIn("horarios", com("coletor", "horarios", ""))

    def test_senha_com_porcentagem(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "config.ini"
            arquivo.write_text("[banco]\nsenha = 100%segura\n", encoding="utf-8")
            self.assertEqual(coletor.ler_config(arquivo).get("banco", "senha"), "100%segura")
            with self.assertRaises(ConfigInvalida):
                coletor.ler_config(Path(pasta) / "nao-existe.ini")

    def test_o_painel_nao_sobe_com_o_config_do_coletor(self):
        import app
        with self.assertRaises(SystemExit) as c:
            app.Aplicacao(config())
        self.assertIn("coletor.py", str(c.exception))


class TestBatida(Base):
    def test_primeira_vez_espera_o_proximo_horario(self):
        self.assertEqual(self.batida("10:00"), coletor.FEITO)
        self.assertEqual((ErpFalso.conexoes, self.site.pacotes), (0, []))
        self.assertEqual(self.estado()["atendido"], "2026-12-14T10:00:00")
        self.assertEqual(self.batida("12:29"), coletor.FEITO)
        self.assertEqual(ErpFalso.conexoes, 0)

    def test_extrai_no_horario_e_envia_sem_planilhas(self):
        self.batida("10:00")
        self.assertEqual(self.batida("12:31"), coletor.FEITO)
        self.assertEqual(ErpFalso.conexoes, 1)
        self.assertEqual(ErpFalso.isolamentos, ["snapshot"])
        self.assertEqual(self.site.pacotes, [["cache.duckdb"]])  # só o cache: o site fica com as planilhas que tem
        self.assertEqual(self.site.planilha.read_bytes(), b"a planilha que o site ja tinha")
        # o site recebeu um cache que diz de onde veio e de quando é (a hora da leitura, e não a de um arquivo)
        info = self.site.cache.info
        self.assertEqual(info["origem"], "coletor")
        self.assertEqual(info["banco_copia"][:10], D.today().isoformat())
        e = self.estado()
        self.assertEqual((e["atendido"], e["enviado"], e["erro"]), ("2026-12-14T12:30:00", info["extraido_em"], None))
        # o mesmo horário não é atendido duas vezes; o seguinte, sim
        self.batida("12:32")
        self.batida("18:59")
        self.assertEqual((ErpFalso.conexoes, len(self.site.pacotes)), (1, 1))
        self.batida("19:00")
        self.assertEqual((ErpFalso.conexoes, len(self.site.pacotes)), (2, 2))

    def test_agora_extrai_fora_da_agenda(self):
        self.assertEqual(self.batida("10:00", forcar=True), coletor.FEITO)
        self.assertEqual((ErpFalso.conexoes, len(self.site.pacotes)), (1, 1))
        # o horário das 06:30, que já tinha passado, fica atendido: nada de extrair de novo em seguida
        self.batida("10:01")
        self.assertEqual(ErpFalso.conexoes, 1)

    def test_sem_enviar_nao_manda_nem_depois(self):
        self.batida("10:00", forcar=True, enviar=False)
        self.assertEqual((ErpFalso.conexoes, self.site.pacotes), (1, []))
        self.batida("10:01")  # quem pediu sem enviar quer olhar antes: a batida seguinte não manda por conta própria
        self.assertEqual((ErpFalso.conexoes, self.site.pacotes), (1, []))
        self.batida("12:30")  # a leitura seguinte da agenda segue normal
        self.assertEqual((ErpFalso.conexoes, len(self.site.pacotes)), (2, 1))

    def test_banco_fora_do_ar_espera_e_tenta_de_novo(self):
        self.batida("10:00")
        ErpFalso.falhar = RuntimeError("Unable to complete network request to host")  # o TI parou o banco
        self.assertEqual(self.batida("12:31"), coletor.FALHA_EXTRACAO)
        e = self.estado()
        self.assertEqual((e["extracao_falhas"], e["extracao_proxima"], e["atendido"]),
                         (1, "2026-12-14T12:41:00", "2026-12-14T10:00:00"))
        self.assertIn("Unable to complete", e["erro"])
        self.assertEqual(self.site.pacotes, [])
        self.batida("12:35")  # dentro da espera: nem tenta conectar
        self.assertEqual(ErpFalso.conexoes, 1)
        self.assertEqual(self.batida("12:41"), coletor.FALHA_EXTRACAO)  # tentou de novo, o banco ainda fora
        self.assertEqual(self.estado()["extracao_proxima"], "2026-12-14T13:01:00")  # agora 20 min
        ErpFalso.falhar = None  # o banco voltou: ninguém precisa religar nada
        self.assertEqual(self.batida("13:01"), coletor.FEITO)
        e = self.estado()
        self.assertEqual((ErpFalso.conexoes, len(self.site.pacotes), e["extracao_falhas"], e["erro"]), (3, 1, 0, None))

    def test_site_fora_do_ar_guarda_o_cache_e_envia_depois(self):
        self.batida("10:00")
        self.site.fora_do_ar = True
        self.assertEqual(self.batida("12:31"), coletor.FALHA_ENVIO)
        e = self.estado()
        self.assertEqual((e["envio_falhas"], e["envio_proxima"], e.get("enviado")), (1, "2026-12-14T12:33:00", None))
        self.site.fora_do_ar = False
        self.batida("12:32")  # dentro da espera
        self.assertEqual(self.site.pacotes, [])
        self.assertEqual(self.batida("12:33"), coletor.FEITO)
        self.assertEqual((ErpFalso.conexoes, len(self.site.pacotes)), (1, 1))  # manda o mesmo cache, sem ler o ERP de novo
        self.assertEqual(self.estado()["enviado"], self.estado()["cache"])

    def test_chave_errada_e_recusada_pelo_site(self):
        self.site.fechar()
        self.site = SiteFalso(Path(self._tmp.name) / "outro-site", chave="outra-chave")
        self.batida("10:00")
        self.assertEqual(self.batida("12:31"), coletor.FALHA_ENVIO)
        self.assertIn("assinatura inválida", self.estado()["erro"])
        self.assertFalse(self.site.cache.pronto())

    def test_uma_batida_por_vez(self):
        (self.pasta / "dados").mkdir()
        with coletor.trava(self.pasta / "dados" / "coletor.lock") as minha:
            self.assertTrue(minha)
            self.assertEqual(self.batida("12:31", forcar=True), coletor.OCUPADO)
            self.assertEqual(ErpFalso.conexoes, 0)
        self.assertEqual(self.batida("12:31", forcar=True), coletor.FEITO)  # solta a trava: a seguinte roda

    def test_cache_trocado_a_mao_nao_e_enviado(self):
        self.batida("10:00", forcar=True, enviar=False)
        e = Estado(self.pasta / "dados" / "coletor_estado.json")
        e.dados["cache"] = "2026-12-01T08:00:00"  # o estado fala de um cache que não é o da pasta
        e.gravar()
        self.assertEqual(self.batida("10:01"), coletor.FEITO)
        self.assertEqual(self.site.pacotes, [])


class TestHistoricoEAndamento(Base):
    """O que o sinal conta ao site: as últimas leituras (no estado) e a leitura em curso (num arquivo à parte)."""

    def ultima(self) -> dict:
        return self.estado()["historico"][0]

    def andamento(self) -> Path:
        return self.pasta / "dados" / "coletor_andamento.json"

    def test_leitura_da_agenda_entra_no_historico(self):
        self.batida("06:00")  # a primeira vez só prepara
        self.assertEqual(self.batida("06:30"), coletor.FEITO)
        h = self.ultima()
        self.assertEqual((h["origem"], h["pedido"], h["resultado"], h["erro"], h["data_ref"]),
                         ("agenda", None, "feito", None, self.estado()["data_ref"]))
        self.assertEqual(h["extraido_em"], self.estado()["enviado"])
        self.assertGreater(h["tamanho"], 1000)
        self.assertLessEqual(h["inicio"], h["fim"])
        self.assertFalse(self.andamento().exists())  # só existe durante a leitura

    def test_pedido_do_site_e_leitura_a_mao(self):
        self.assertEqual(self.batida("10:00", pedido=7), coletor.FEITO)  # lê fora da agenda, como o --agora
        self.assertEqual((self.ultima()["origem"], self.ultima()["pedido"]), ("pedido", 7))
        self.assertEqual(self.batida("10:20", forcar=True), coletor.FEITO)
        self.assertEqual([(h["origem"], h["pedido"]) for h in self.estado()["historico"]], [("manual", None), ("pedido", 7)])

    def test_horario_da_agenda_logo_depois_de_um_pedido_nao_le_de_novo(self):
        """Pedido às 12:20; às 12:30 chega o horário da agenda: a leitura do pedido já vale por ele (menos de 15 min)."""
        self.batida("06:00")
        self.assertEqual(self.batida("12:20", pedido=7), coletor.FEITO)
        leituras = ErpFalso.conexoes
        with self.assertLogs("bi.coletor", "INFO") as logs:
            logging.disable(logging.NOTSET)
            self.assertEqual(self.batida("12:30"), coletor.FEITO)
        self.assertTrue(any("horário das 12:30 atendido pela leitura que terminou às 12:20" in m for m in logs.output))
        self.assertEqual(ErpFalso.conexoes, leituras)  # não conectou no ERP
        self.assertEqual(self.estado()["atendido"], "2026-12-14T12:30:00")
        self.assertEqual(self.batida("12:31"), coletor.FEITO)
        self.assertEqual(ErpFalso.conexoes, leituras)
        self.assertEqual(self.batida("19:00"), coletor.FEITO)  # o horário seguinte lê normalmente
        self.assertGreater(ErpFalso.conexoes, leituras)
        self.assertEqual(self.ultima()["origem"], "agenda")

    def test_leitura_antiga_nao_cobre_o_horario(self):
        self.batida("06:00")
        self.assertEqual(self.batida("12:10", pedido=7), coletor.FEITO)  # terminou 20 min antes do horário
        leituras = ErpFalso.conexoes
        self.assertEqual(self.batida("12:30"), coletor.FEITO)
        self.assertGreater(ErpFalso.conexoes, leituras)
        agenda = coletor.Agenda(horarios=(dt.time(12, 30),), intervalo_pedido=0)
        marco = SEG.replace(hour=12, minute=30)
        feita = lambda fim: {"historico": [{"fim": fim, "resultado": "feito"}]}  # noqa: E731
        self.assertIsNone(coletor._leitura_que_cobre(agenda, feita("2026-12-14T12:29:59"), marco))  # sem a regra dos 15 min
        self.assertEqual(coletor._leitura_que_cobre(agenda, feita("2026-12-14T12:33:00"), marco),  # atravessou o horário
                         SEG.replace(hour=12, minute=33))
        self.assertIsNone(coletor._leitura_que_cobre(agenda, {"historico": [{"fim": "2026-12-14T12:33:00",
                                                                             "resultado": "falhou"}]}, marco))

    def test_leitura_que_falha(self):
        ErpFalso.falhar = RuntimeError("Error while connecting to database")
        self.assertEqual(self.batida("10:00", forcar=True), coletor.FALHA_EXTRACAO)
        h = self.ultima()
        self.assertEqual(h["resultado"], "falhou")
        self.assertIn("Error while connecting", h["erro"])
        self.assertFalse(self.andamento().exists())

    def test_envio_pendente_vira_feito_quando_o_site_volta(self):
        self.site.fora_do_ar = True
        self.assertEqual(self.batida("10:00", forcar=True), coletor.FALHA_ENVIO)
        self.assertEqual(self.ultima()["resultado"], "envio_pendente")
        self.assertIn("sem conexão", self.ultima()["erro"])
        self.site.fora_do_ar = False
        self.assertEqual(self.batida("10:40"), coletor.FEITO)  # só o envio que faltava
        self.assertEqual(len(self.estado()["historico"]), 1)
        self.assertEqual((self.ultima()["resultado"], self.ultima()["erro"]), ("feito", None))
        self.assertGreater(self.ultima()["tamanho"], 1000)

    def test_sem_enviar_fica_fora_do_que_vai_ao_site(self):
        self.batida("10:00", forcar=True, enviar=False)
        self.assertEqual(self.ultima()["resultado"], "sem_envio")

    def test_guarda_as_dez_ultimas(self):
        e = {}
        for i in range(13):
            coletor._no_historico(e, {"inicio": f"2026-12-{i + 1:02d}T06:30:00", "resultado": "feito"})
        coletor._no_historico(e, {"inicio": "2026-12-13T06:30:00", "resultado": "falhou"})  # a mesma leitura: troca
        self.assertEqual(len(e["historico"]), 10)
        self.assertEqual((e["historico"][0]["inicio"], e["historico"][0]["resultado"]), ("2026-12-13T06:30:00", "falhou"))

    def test_andamento_durante_a_leitura(self):
        """A leitura em curso fica num arquivo: quando começou, a etapa, a consulta e quanto levou a anterior."""
        visto = []
        extrair = coletor._extrair

        def espiar(*a, **k):
            logging.getLogger("bi.fb").debug("%.2f s, %d linhas: %s", 0.1, 5, "SELECT 1")  # o que bi/fb.py anota
            logging.getLogger("bi.fb").debug("%.2f s, %d linhas: %s", 0.1, 5, "SELECT 2")
            visto.append(json.loads(self.andamento().read_text(encoding="utf-8")))
            return extrair(*a, **k)

        def espiar_o_log(*a, **k):
            visto.append(logging.getLogger("bi.fb").propagate)  # as consultas só contam: não vão uma a uma para o log
            return espiar(*a, **k)

        logging.disable(logging.NOTSET)  # o contador escuta o log de depuração do bi.fb
        with mock.patch.object(coletor, "_extrair", espiar_o_log):
            self.assertEqual(self.batida("10:00", pedido=3), coletor.FEITO)
        self.assertIs(visto.pop(0), False)
        self.assertTrue(logging.getLogger("bi.fb").propagate)
        a = visto[0]
        self.assertEqual((a["origem"], a["pedido"], a["fase"], a["consultas"], a["total"], a["esperado"]),
                         ("pedido", 3, "lendo", 2, coletor.CONSULTAS_PADRAO, coletor.ESPERADO_PADRAO))
        self.assertEqual(a["inicio"], self.ultima()["inicio"])
        self.assertEqual(self.estado()["consultas"], 2)  # o total da próxima barra é o desta leitura
        self.assertFalse(self.andamento().exists())
        self.assertEqual(logging.getLogger("bi.fb").level, logging.NOTSET)  # o log do bi.fb volta ao que era


class TestSinal(unittest.TestCase):
    AGENDA = coletor.Agenda(horarios=(dt.time(6, 30), dt.time(12, 30), dt.time(19, 0)), dias=frozenset(range(6)),
                            tempo_maximo=30)

    def test_o_que_o_sinal_conta(self):
        estado = {"historico": [{"inicio": f"2026-12-{d:02d}T06:30:00", "resultado": "feito"} for d in range(1, 15)],
                  "erro": "extração: banco fora do ar", "extracao_proxima": "2026-12-14T10:40:00"}
        s = coletor.montar_sinal(self.AGENDA, estado, SEG.replace(hour=10, minute=30))
        self.assertEqual((s["v"], s["agora"], s["proxima"], s["marco"], s["intervalo_pedido_min"], s["tempo_maximo_min"]),
                         (1, "2026-12-14T10:30:00", "2026-12-14T12:30:00", "2026-12-14T06:30:00", 15, 30))
        self.assertEqual(s["agenda"], "às 06:30, 12:30, 19:00 (seg, ter, qua, qui, sex, sab)")
        self.assertEqual((len(s["ultimas"]), s["andamento"], s["recusado"]), (10, None, None))
        self.assertEqual(s["espera"], {"erro": "extração: banco fora do ar", "proxima": "2026-12-14T10:40:00"})
        json.dumps(s)  # vai como JSON

    def test_erro_antigo_sem_nova_tentativa_marcada_nao_vai(self):
        s = coletor.montar_sinal(self.AGENDA, {"erro": "envio: site fora do ar"}, SEG)
        self.assertEqual(s["espera"], {"erro": None, "proxima": None})

    def test_recusa_o_pedido_logo_depois_de_uma_leitura(self):
        agora = SEG.replace(hour=10, minute=30)
        lida = lambda resultado, fim: {"historico": [{"inicio": "2026-12-14T10:00:00", "fim": fim,  # noqa: E731
                                                     "resultado": resultado}]}
        self.assertIn("terminou às 10:20; o coletor só atende outro pedido a partir das 10:35",
                      coletor._recusa(self.AGENDA, lida("feito", "2026-12-14T10:20:00"), agora))
        self.assertIsNone(coletor._recusa(self.AGENDA, lida("feito", "2026-12-14T10:15:00"), agora))  # 15 min cravados
        self.assertIsNone(coletor._recusa(self.AGENDA, lida("falhou", "2026-12-14T10:29:00"), agora))  # não leu o ERP
        self.assertIsNone(coletor._recusa(self.AGENDA, {}, agora))
        sem_regra = coletor.Agenda(horarios=(dt.time(6, 30),), intervalo_pedido=0)
        self.assertIsNone(coletor._recusa(sem_regra, lida("feito", "2026-12-14T10:29:00"), agora))

    def test_intervalo_do_pedido_no_config(self):
        self.assertEqual(coletor.Agenda.do_ini(config()).intervalo_pedido, 15)
        self.assertEqual(coletor.Agenda.do_ini(config(intervalo_pedido_min="0")).intervalo_pedido, 0)
        for errado in ("-1", "500", "quinze"):
            with self.assertRaisesRegex(coletor.ConfigInvalida, "intervalo_pedido_min"):
                coletor.Agenda.do_ini(config(intervalo_pedido_min=errado))

    def test_site_que_nao_responde_nao_derruba_o_coletor(self):
        ini = config()
        ini.set("publicacao", "enviar_para", "http://127.0.0.1:9")  # porta fechada
        resposta, erro = coletor.enviar_sinal(ini, {"v": 1}, espera=2)
        self.assertIsNone(resposta)
        self.assertTrue(erro)

    def test_o_sinal_chega_assinado(self):
        """Um servidor de verdade nesta máquina: confere a rota, a assinatura (como o site confere) e a resposta."""
        from http.server import BaseHTTPRequestHandler, HTTPServer

        from bi.publicacao import conferir_assinatura

        recebidos = []

        class Site(BaseHTTPRequestHandler):
            def do_POST(self):
                corpo = self.rfile.read(int(self.headers["Content-Length"]))
                conferir_assinatura(CHAVE, self.headers["X-BI-Data"], self.headers["X-BI-Assinatura"],
                                    hashlib.sha256(corpo).hexdigest())
                recebidos.append((self.path, json.loads(corpo)))
                resposta = b'{"ok": true, "pedido": 12}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(resposta)))
                self.end_headers()
                self.wfile.write(resposta)

            def log_message(self, *a):
                pass

        servidor = HTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        ini = config()
        ini.set("publicacao", "enviar_para", f"http://127.0.0.1:{servidor.server_port}/")
        resposta, erro = coletor.enviar_sinal(ini, {"v": 1, "agenda": "às 06:30"})
        self.assertEqual((resposta, erro), ({"ok": True, "pedido": 12}, None))
        self.assertEqual(recebidos, [("/api/coletor/sinal", {"v": 1, "agenda": "às 06:30"})])


class TestCarteiraNoColetor(Base):
    """O histórico da carteira sem PostgreSQL: sai do cache anterior e segue no novo."""

    def test_sem_a_semente_nao_comeca_um_historico_novo(self):
        ErpFalso.clientes, ErpFalso.detalhes = [(1, "MERCADO", ES)], [detalhe(1)]
        self.batida("10:00", forcar=True)
        self.assertTrue(self.site.cache.sem_carteira)  # o site mostra "aguardando", e não um histórico de um dia só
        self.assertIn("semente", self.site.cache.info["carteira_erro"])
        self.assertIn("semente", self.estado()["carteira_erro"])

    def test_continua_o_historico_do_pc(self):
        self.semente(vigencias=[(1, D(2026, 9, 15), None, ES, False, "ES", 1, "ROTA 1", "MERCADO")],
                     retratos=[(D(2026, 9, 15), 1, 1, 0, 0)])
        hoje = D.today()
        # o 1 continua igual e o 2 é novo
        ErpFalso.clientes, ErpFalso.detalhes = [(1, "MERCADO", ES), (2, "PADARIA", BA)], [detalhe(1), detalhe(2, "BA")]
        self.batida("10:00", forcar=True)
        c = self.site.cache
        self.assertNotIn("carteira_erro", c.info)
        self.assertEqual(c.consulta("SELECT id_cliente, de, ate, id_vendedor FROM clientes_vigencias ORDER BY 1, 2"),
                         [(1, D(2026, 9, 15), None, ES), (2, hoje, None, BA)])
        self.assertEqual(c.consulta("SELECT * FROM carteira_retratos ORDER BY 1"),
                         [(D(2026, 9, 15), 1, 1, 0, 0), (hoje, 2, 1, 0, 0)])
        # na leitura seguinte do mesmo dia o 2 foi inativado: o trecho aberto hoje não deixa rastro, e o 1 trocou de
        # vendedor: fecha o trecho de ontem e abre o de hoje
        ErpFalso.clientes, ErpFalso.detalhes = [(1, "MERCADO", BA), (2, "PADARIA", BA)], [detalhe(1), detalhe(2, inativo=1)]
        self.batida("10:05", forcar=True)
        self.assertEqual(c.consulta("SELECT id_cliente, de, ate, id_vendedor FROM clientes_vigencias ORDER BY 1, 2"),
                         [(1, D(2026, 9, 15), hoje - dt.timedelta(days=1), ES), (1, hoje, None, BA)])
        self.assertEqual(c.consulta("SELECT * FROM carteira_retratos WHERE data = ?", [hoje]), [(hoje, 1, 1, 1, 1)])


class TestTestar(Base):
    def rodar(self) -> tuple[int, str]:
        linhas: list[str] = []
        with mock.patch.object(coletor, "_relogio_do_site", lambda destino: (200, 3.0)):
            saida = coletor.testar(self.ini, self.pasta, escrever=linhas.append)
        return saida, "\n".join(linhas)

    def test_tudo_certo(self):
        self.semente(vigencias=[], retratos=[(D(2026, 9, 15), 1, 1, 0, 0), (D(2026, 12, 13), 1, 0, 0, 0)])
        saida, texto = self.rodar()
        self.assertEqual(saida, 0, texto)
        self.assertIn(f"leu as {len(TABELAS_ERP)} tabelas", texto)
        self.assertIn("não tem permissão de gravação", texto)
        self.assertIn("2 dia(s), o último em 13/12/2026", texto)
        self.assertIn("Tudo certo", texto)
        self.assertEqual(self.site.pacotes, [])  # o teste não manda nada

    def test_tabela_sem_permissao_aparece_pelo_nome(self):
        ErpFalso.sem_grant = ("LISTABRINDE", "PROMOTORES")
        saida, texto = self.rodar()
        self.assertEqual(saida, 1)
        self.assertIn("FALHOU  LISTABRINDE: no permission", texto)
        self.assertIn("FALHOU  PROMOTORES", texto)
        self.assertNotIn("FALHOU  VENDAS", texto)

    def test_avisa_permissao_de_gravacao_e_a_falta_da_semente(self):
        ErpFalso.escrita = [("VENDAS", "U", "PUBLIC"), ("VENDAS", "D", "PUBLIC"), ("CLIENTES", "I", "BI_LEITURA")]
        saida, texto = self.rodar()
        self.assertEqual(saida, 0, texto)  # avisos não impedem: a transação somente leitura segura
        self.assertIn("pode gravar em 2 tabela(s)", texto)
        self.assertIn("CLIENTES, VENDAS", texto)
        self.assertIn("a semente", texto)

    def test_config_errada_nem_conecta(self):
        self.ini.set("banco", "senha", "")
        saida, texto = self.rodar()
        self.assertEqual((saida, ErpFalso.conexoes), (1, 0))
        self.assertIn("usuario e senha", texto)

    def test_o_banco_confirma_a_transacao_somente_leitura(self):
        saida, texto = self.rodar()
        self.assertIn("o banco confirma: a transação desta conexão é somente leitura", texto)
        ErpFalso.somente_leitura = 0  # se um dia a conexão não abrir em modo de leitura, o teste não passa
        saida, texto = self.rodar()
        self.assertEqual(saida, 1)
        self.assertIn("NÃO vê a transação desta conexão como somente leitura", texto)
        self.assertIn("não ligue o coletor", texto)

    def test_com_o_administrador_do_banco_avisa(self):
        self.ini.set("banco", "usuario", "SYSDBA")
        saida, texto = self.rodar()
        self.assertEqual(saida, 0, texto)  # é aceito, com o aviso do que deixa de proteger
        self.assertIn("conectou como SYSDBA", texto)
        self.assertIn("AVISO   conectado como SYSDBA", texto)
        self.assertIn("a permissão não impede gravação", texto)
        self.assertIn("o banco confirma: a transação desta conexão é somente leitura", texto)
        self.assertNotIn("não tem permissão de gravação", texto)  # do administrador não se diz isso
        self.assertFalse(any("RDB$USER_PRIVILEGES" in s for s in ErpFalso.sqls))

    def test_banco_que_nao_conecta(self):
        ErpFalso.falhar = RuntimeError("Your user name and password are not defined")
        saida, texto = self.rodar()
        self.assertEqual(saida, 1)
        self.assertIn("não conectou em 10.0.0.5", texto)
        self.assertNotIn("100%segura", texto)  # a senha nunca aparece

    def test_relogio_muito_diferente_do_site(self):
        linhas: list[str] = []
        with mock.patch.object(coletor, "_relogio_do_site", lambda destino: (200, 20 * 60.0)):
            saida = coletor.testar(self.ini, self.pasta, escrever=linhas.append)
        self.assertEqual(saida, 1)
        self.assertIn("20 min diferente do site", "\n".join(linhas))


class TestMedir(Base):
    def test_mede_sem_enviar(self):
        linhas: list[str] = []
        self.assertEqual(coletor.medir(self.ini, self.pasta, escrever=linhas.append), coletor.FEITO)
        texto = "\n".join(linhas)
        self.assertIn("Tempo total", texto)
        self.assertIn("transações iniciadas no período", texto)
        self.assertEqual(len(list((self.pasta / "logs").glob("medicao-*.txt"))), 1)
        self.assertEqual(self.site.pacotes, [])
        # e nenhuma batida seguinte manda o cache da medição
        self.batida("10:00")
        self.batida("10:01")
        self.assertEqual(self.site.pacotes, [])

    def test_com_enviar_manda_no_fim(self):
        self.assertEqual(coletor.medir(self.ini, self.pasta, enviar=True, escrever=lambda t: None), coletor.FEITO)
        self.assertEqual(len(self.site.pacotes), 1)
        self.assertEqual(self.estado()["enviado"], self.site.cache.info["extraido_em"])

    def test_extracao_que_falha(self):
        ErpFalso.falhar = RuntimeError("connection rejected by remote interface")
        linhas: list[str] = []
        self.assertEqual(coletor.medir(self.ini, self.pasta, escrever=linhas.append), coletor.FALHA_EXTRACAO)
        self.assertIn("A EXTRAÇÃO FALHOU", "\n".join(linhas))


class TestPermissoes(unittest.TestCase):
    def test_um_grant_de_leitura_por_tabela(self):
        sql = coletor.permissoes("bi_leitura")
        comandos = [linha for linha in sql.splitlines() if linha.startswith("GRANT")]
        self.assertEqual(comandos, [f"GRANT SELECT ON {t} TO BI_LEITURA;" for t in TABELAS_ERP])
        self.assertTrue(sql.rstrip().endswith("COMMIT;"))
        for escrita in ("INSERT", "UPDATE", "DELETE", " ALL "):
            self.assertNotIn(escrita, " ".join(comandos))


class TestSoSelect(Base):
    """O coletor só manda SELECT ao banco do ERP. Estes testes conferem o código que vai no pacote, e não a intenção:
    com o SYSDBA o banco não recusa gravação pela permissão, então o que protege é a transação somente leitura
    (tests/test_fb.py) e isto aqui."""

    RAIZ = Path(coletor.__file__).resolve().parent.parent

    def pacote(self) -> dict[str, ast.AST]:
        """Os arquivos .py que o montar_pacote.ps1 leva para a máquina do coletor, já lidos."""
        ps1 = (self.RAIZ / "deploy" / "coletor" / "montar_pacote.ps1").read_text(encoding="utf-8")
        nomes = sorted(n.replace("\\", "/") for n in re.findall(r'"([\w\\]+\.py)"\s*=', ps1))
        self.assertEqual(nomes, ["bi/__init__.py", "bi/cache.py", "bi/carteira.py", "bi/coletor.py", "bi/fb.py",
                                 "bi/publicacao.py", "coletor.py"])
        # a imagem Docker copia os mesmos arquivos
        dockerfile = (self.RAIZ / "deploy" / "coletor" / "Dockerfile").read_text(encoding="utf-8")
        copiados = sorted(n for linha in dockerfile.splitlines() if linha.startswith("COPY ")
                          for n in linha.split()[1:-1])
        self.assertEqual(copiados, nomes)
        return {n: ast.parse((self.RAIZ / n).read_text(encoding="utf-8")) for n in nomes}

    @staticmethod
    def texto(no: ast.AST) -> str | None:
        """O SQL de um argumento escrito no código: texto fixo, ou com o nome de uma tabela no meio (f"... {tabela}")."""
        if isinstance(no, ast.Constant) and isinstance(no.value, str):
            return no.value
        if isinstance(no, ast.JoinedStr):
            return "".join(p.value if isinstance(p, ast.Constant) else "TABELA" for p in no.values)
        return None

    def test_todo_sql_escrito_para_o_erp_e_select(self):
        consultas = []
        for nome, arvore in self.pacote().items():
            for no in ast.walk(arvore):
                # quem recebe a conexão com o Firebird chama-a sempre de bd
                if isinstance(no, (ast.With, ast.Assign)):
                    pares = ([(i.context_expr, i.optional_vars) for i in no.items] if isinstance(no, ast.With)
                             else [(no.value, t) for t in no.targets])
                    for origem, destino in pares:
                        if (isinstance(origem, ast.Call) and isinstance(origem.func, ast.Name)
                                and origem.func.id in ("BancoSomenteLeitura", "_banco") and destino is not None):
                            self.assertEqual(getattr(destino, "id", None), "bd", f"{nome}:{no.lineno}")
                if (isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute) and no.func.attr == "consulta"
                        and isinstance(no.func.value, ast.Name) and no.func.value.id == "bd"):
                    sql = self.texto(no.args[0])
                    # o SQL está escrito ali mesmo: nada montado com dados de fora
                    self.assertIsNotNone(sql, f"{nome}:{no.lineno}: o SQL não é um texto fixo")
                    fb.conferir_select(sql)  # SomenteLeitura se não for um SELECT só
                    self.assertTrue(sql.lstrip().upper().startswith("SELECT"), f"{nome}:{no.lineno}")
                    consultas.append((nome, no.lineno, sql))
        por_arquivo = {n: sum(1 for a, _, _ in consultas if a == n) for n in {a for a, _, _ in consultas}}
        self.assertEqual(set(por_arquivo), {"bi/cache.py", "bi/coletor.py"})  # a extração, e o teste e a medição
        self.assertEqual(por_arquivo["bi/cache.py"], 32)  # as 32 consultas da extração

    def test_so_a_consulta_fala_com_o_firebird(self):
        arvores = self.pacote()
        for nome, arvore in arvores.items():
            if nome == "bi/fb.py":
                continue
            for no in ast.walk(arvore):
                # fora de bi/fb.py ninguém carrega o driver nem pega a conexão, a transação ou o cursor
                if isinstance(no, ast.Import):
                    self.assertNotIn("fdb", [a.name.split(".")[0] for a in no.names], f"{nome}:{no.lineno}")
                if isinstance(no, ast.ImportFrom):
                    self.assertNotEqual((no.module or "").split(".")[0], "fdb", f"{nome}:{no.lineno}")
                if isinstance(no, ast.Attribute) and isinstance(no.value, ast.Name) and no.value.id == "bd":
                    self.assertIn(no.attr, ("consulta", "isolamento"), f"{nome}:{no.lineno}: bd.{no.attr}")
        # em bi/fb.py: um só lugar executa SQL, dentro de consulta(), e a primeira coisa que ela faz é a trava
        execucoes = [no for no in ast.walk(arvores["bi/fb.py"]) if isinstance(no, ast.Attribute)
                     and no.attr in ("execute", "executemany", "callproc", "execute_immediate")]
        self.assertEqual([no.attr for no in execucoes], ["execute"])
        consulta, = [no for no in ast.walk(arvores["bi/fb.py"])
                     if isinstance(no, ast.FunctionDef) and no.name == "consulta"]
        self.assertIn(execucoes[0], list(ast.walk(consulta)))
        primeiro = consulta.body[0]
        self.assertTrue(isinstance(primeiro, ast.Expr) and isinstance(primeiro.value, ast.Call)
                        and primeiro.value.func.id == "conferir_select", "consulta() tem de começar pela trava")

    def test_tudo_o_que_o_coletor_faz_so_manda_select(self):
        # as três coisas que tocam o banco, de ponta a ponta, com o falso que passa cada SQL pela trava de verdade
        ErpFalso.clientes, ErpFalso.detalhes = [(1, "MERCADO", ES)], [detalhe(1)]
        self.assertEqual(self.batida("10:00", forcar=True), coletor.FEITO)
        extracao = list(ErpFalso.sqls)
        self.assertEqual(len(extracao), 32)
        with mock.patch.object(coletor, "_relogio_do_site", lambda destino: (200, 1.0)):
            coletor.testar(self.ini, self.pasta, escrever=lambda t: None)
        coletor.medir(self.ini, self.pasta, escrever=lambda t: None)
        self.assertGreater(len(ErpFalso.sqls), 2 * 32)
        for sql in ErpFalso.sqls:
            self.assertRegex(sql.lstrip(), r"(?i)^select\s")
            for palavra in ("INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "GRANT", "REVOKE", "EXECUTE",
                            "GEN_ID", "SET GENERATOR"):
                self.assertNotRegex(sql.upper(), rf"\b{palavra}\b")


class TestLaco(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.pasta = Path(self._tmp.name)
        self.arquivo = self.pasta / "config.ini"
        self.gravar(config())
        self.parar = threading.Event()
        self.lacos: list[threading.Thread] = []
        self.sinais: list[dict] = []  # o que o laço mandou ao site
        self.respostas: list[dict] = []  # o que o site responde, na ordem (depois: nenhum pedido)
        troca = mock.patch.object(coletor, "enviar_sinal", self.sinal)
        troca.start()
        # Na ordem inversa: primeiro o laço para (ainda com o site falso), depois o site falso sai, depois a pasta.
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(troca.stop)
        self.addCleanup(self.encerrar)

    def encerrar(self):
        self.parar.set()
        for t in self.lacos:
            t.join(15)

    def sinal(self, ini, corpo, espera=10.0):
        self.sinais.append(corpo)
        return (self.respostas.pop(0) if self.respostas else {"ok": True, "pedido": None}), None

    def gravar(self, ini: configparser.ConfigParser):
        with open(self.arquivo, "w", encoding="utf-8") as f:
            ini.write(f)

    def laco(self, comando: list[str]) -> threading.Thread:
        t = threading.Thread(target=coletor.laco, args=(self.arquivo, self.pasta, comando),
                             kwargs={"pausa": 0.05, "parar": self.parar}, daemon=True)
        t.start()
        self.lacos.append(t)
        return t

    def esperar(self, condicao, segundos: float = 15.0) -> bool:
        limite = time.monotonic() + segundos
        while time.monotonic() < limite:
            if condicao():
                return True
            time.sleep(0.05)
        return False

    def test_chama_a_batida_e_para_quando_mandam(self):
        marca = self.pasta / "bateu.txt"
        t = self.laco([sys.executable, "-c", f"open({str(marca)!r}, 'a').write('x')"])
        self.assertTrue(self.esperar(marca.exists))  # sem estado ainda: há o que fazer
        self.parar.set()
        t.join(10)
        self.assertFalse(t.is_alive())

    def test_parar_encerra_a_batida_em_andamento(self):
        marca = self.pasta / "comecou.txt"
        t = self.laco([sys.executable, "-c",
                       f"import time; open({str(marca)!r}, 'w').write('x'); time.sleep(120)"])
        self.assertTrue(self.esperar(marca.exists))
        inicio = time.monotonic()
        self.parar.set()  # o docker stop
        t.join(15)
        self.assertFalse(t.is_alive())
        self.assertLess(time.monotonic() - inicio, 10)  # não esperou os 120 s da batida

    def test_batida_que_passa_do_tempo_maximo_e_encerrada(self):
        self.gravar(config(tempo_maximo_min="5"))
        with mock.patch.object(coletor, "FOLGA_DO_LACO", -5 * 60 + 0.5), self.assertLogs("bi.coletor", "ERROR") as logs:
            t = self.laco([sys.executable, "-c", "import time; time.sleep(120)"])
            self.assertTrue(self.esperar(lambda: any("passou de 5 min" in m for m in logs.output)))
            self.parar.set()
            t.join(15)
        self.assertFalse(t.is_alive())

    def test_manda_o_sinal_a_cada_volta(self):
        t = self.laco([sys.executable, "-c", "pass"])
        self.assertTrue(self.esperar(lambda: len(self.sinais) >= 3))
        self.parar.set()
        t.join(10)
        s = self.sinais[0]
        self.assertEqual((s["v"], s["andamento"], s["recusado"], s["intervalo_pedido_min"]), (1, None, None, 15))

    def test_pedido_do_site_vira_uma_batida_com_o_numero_dele(self):
        (self.pasta / "dados").mkdir()
        estado = Estado(self.pasta / "dados" / "coletor_estado.json")
        estado.dados["atendido"] = dt.datetime.now().isoformat(timespec="seconds")  # nada a fazer pela agenda
        estado.gravar()
        marca = self.pasta / "argumentos.txt"
        self.respostas[:] = [{"ok": True, "pedido": None}, {"ok": True, "pedido": 12}]
        with self.assertLogs("bi.coletor", "INFO") as logs:
            t = self.laco([sys.executable, "-c",
                           f"import sys; open({str(marca)!r}, 'a').write(' '.join(sys.argv[1:]) + '|')", "--uma-vez"])
            self.assertTrue(self.esperar(lambda: marca.exists() and "--pedido 12" in marca.read_text()))
            self.parar.set()
            t.join(10)
        self.assertTrue(any("pediu uma sincronização agora (pedido 12)" in m for m in logs.output))

    def test_pedido_logo_depois_de_uma_leitura_e_recusado(self):
        (self.pasta / "dados").mkdir()
        estado = Estado(self.pasta / "dados" / "coletor_estado.json")
        agora = dt.datetime.now()
        estado.dados.update(atendido=agora.isoformat(timespec="seconds"),  # nada a fazer pela agenda
                            historico=[{"inicio": (agora - dt.timedelta(minutes=8)).isoformat(timespec="seconds"),
                                        "fim": (agora - dt.timedelta(minutes=2)).isoformat(timespec="seconds"),
                                        "resultado": "feito"}])
        estado.gravar()
        marca = self.pasta / "bateu.txt"
        self.respostas[:] = [{"ok": True, "pedido": 12}]
        t = self.laco([sys.executable, "-c", f"open({str(marca)!r}, 'a').write('x')"])
        self.assertTrue(self.esperar(lambda: any(s["recusado"] for s in self.sinais)))
        self.parar.set()
        t.join(10)
        recusado = next(s["recusado"] for s in self.sinais if s["recusado"])
        self.assertEqual(recusado["pedido"], 12)
        self.assertIn("só atende outro pedido a partir das", recusado["motivo"])
        self.assertFalse(marca.exists())  # nenhuma batida foi chamada

    def test_resposta_do_site_que_nao_e_um_pedido_e_ignorada(self):
        (self.pasta / "dados").mkdir()
        estado = Estado(self.pasta / "dados" / "coletor_estado.json")
        estado.dados["atendido"] = dt.datetime.now().isoformat(timespec="seconds")
        estado.gravar()
        marca = self.pasta / "bateu.txt"
        self.respostas[:] = [{"pedido": "12; rm -rf /"}, {"pedido": True}, {"pedido": -4}, {"comando": "x"}, {"pedido": 2.5}]
        t = self.laco([sys.executable, "-c", f"open({str(marca)!r}, 'a').write('x')"])
        self.assertTrue(self.esperar(lambda: len(self.sinais) >= 8))
        self.parar.set()
        t.join(10)
        self.assertFalse(marca.exists())

    def test_conta_o_andamento_durante_a_batida(self):
        (self.pasta / "dados").mkdir()
        andamento = self.pasta / "dados" / "coletor_andamento.json"
        programa = (f"import json, time; open({str(andamento)!r}, 'w').write(json.dumps("
                    "{'inicio': '2026-12-14T06:30:01', 'origem': 'agenda', 'pedido': None, 'fase': 'lendo', "
                    "'consultas': 4, 'total': 32, 'esperado': 330})); time.sleep(120)")
        with mock.patch.object(coletor, "SINAL_NA_LEITURA", 0.2):
            t = self.laco([sys.executable, "-c", programa])
            self.assertTrue(self.esperar(lambda: any(s["andamento"] for s in self.sinais)))
            self.parar.set()
            t.join(15)
        a = next(s["andamento"] for s in self.sinais if s["andamento"])
        self.assertEqual((a["fase"], a["consultas"], a["inicio"]), ("lendo", 4, "2026-12-14T06:30:01"))

    def test_leitura_encerrada_no_tempo_maximo_entra_como_falha_e_espera(self):
        """A batida que o laço encerra à força deixa o andamento para trás: vira falha no histórico, e a próxima
        tentativa espera (uma leitura travada não emenda na outra)."""
        self.gravar(config(tempo_maximo_min="5"))
        (self.pasta / "dados").mkdir()
        andamento = self.pasta / "dados" / "coletor_andamento.json"
        programa = (f"import json, time; open({str(andamento)!r}, 'w').write(json.dumps("
                    "{'inicio': '2026-12-14T06:30:01', 'origem': 'pedido', 'pedido': 9, 'fase': 'lendo'})); time.sleep(120)")
        arquivo = self.pasta / "dados" / "coletor_estado.json"
        with mock.patch.object(coletor, "FOLGA_DO_LACO", -5 * 60 + 1.5), self.assertLogs("bi.coletor", "ERROR"):
            t = self.laco([sys.executable, "-c", programa])
            self.assertTrue(self.esperar(lambda: Estado(arquivo).dados.get("historico")))
            self.parar.set()
            t.join(15)
        e = Estado(arquivo).dados
        h = e["historico"][0]
        self.assertEqual((h["inicio"], h["origem"], h["pedido"], h["resultado"]), ("2026-12-14T06:30:01", "pedido", 9, "falhou"))
        self.assertIn("passou de 5 min", h["erro"])
        self.assertEqual(e["extracao_falhas"], 1)
        self.assertGreater(e["extracao_proxima"], dt.datetime.now().isoformat())
        self.assertFalse(andamento.exists())

    def test_andamento_que_sobrou_de_uma_leitura_interrompida_e_apagado(self):
        (self.pasta / "dados").mkdir()
        andamento = self.pasta / "dados" / "coletor_andamento.json"
        andamento.write_text('{"inicio": "2026-12-14T06:30:01", "fase": "lendo"}', encoding="utf-8")
        self.assertIsNone(coletor._andamento_de_outra_batida(self.pasta))  # ninguém está lendo: sobrou
        self.assertFalse(andamento.exists())
        andamento.write_text('{"inicio": "2026-12-14T06:30:01", "fase": "lendo"}', encoding="utf-8")
        with coletor.trava(self.pasta / "dados" / "coletor.lock") as minha:  # um --agora rodando à mão
            self.assertTrue(minha)
            self.assertEqual(coletor._andamento_de_outra_batida(self.pasta)["fase"], "lendo")
        self.assertTrue(andamento.exists())

    def test_config_errada_avisa_e_fica_no_ar(self):
        ini = config()
        ini.set("publicacao", "chave", "")
        self.gravar(ini)
        marca = self.pasta / "bateu.txt"
        with self.assertLogs("bi.coletor", "ERROR") as logs:
            t = self.laco([sys.executable, "-c", f"open({str(marca)!r}, 'a').write('x')"])
            self.assertTrue(self.esperar(lambda: any("chave de envio" in m for m in logs.output)))
            time.sleep(0.5)
            self.assertTrue(t.is_alive())  # não sai: o contêiner ficaria reiniciando
            self.assertEqual(len(logs.output), 1)  # avisa uma vez, e não a cada volta
            self.gravar(config())  # corrigiram o config: volta a trabalhar sem reiniciar
            self.assertTrue(self.esperar(marca.exists))
            self.parar.set()
            t.join(10)
        self.assertFalse(t.is_alive())


if __name__ == "__main__":
    unittest.main()
