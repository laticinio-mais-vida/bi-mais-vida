"""Página Sincronização (bi/sincronizacao.py): o sinal do coletor, o pedido de uma leitura na hora, o histórico e a
assinatura do sinal (bi/publicacao.py conferir_assinatura).

Os testes com o banco precisam de BI_TESTE_POSTGRES (veja tests/apoio.py); sem ele, são pulados."""
from __future__ import annotations

import datetime as dt
import hashlib
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from bi import coletor
from bi.publicacao import Recusado, assinar, conferir_assinatura
from bi.sincronizacao import EXPIROU, INTERROMPIDA, Sincronizacao, validar_sinal
from tests.apoio import BaseBanco

CHAVE = "chave-de-teste"
INICIO = dt.datetime(2026, 12, 16, 10, 0)  # o relógio dos testes começa aqui (quarta-feira)


def iso(momento: dt.datetime) -> str:
    """Como o coletor escreve as horas: sem fuso, no horário daqui."""
    return momento.replace(tzinfo=None).isoformat(timespec="seconds")


class TestAssinatura(unittest.TestCase):
    def conferir(self, chave=CHAVE, quando=None, corpo=b'{"v": 1}', assinado_com=CHAVE):
        data = str(int(quando or time.time()))
        h = hashlib.sha256(corpo).hexdigest()
        conferir_assinatura(chave, data, assinar(assinado_com, data, h), h)

    def test_quem_tem_a_chave_passa(self):
        self.conferir()

    def test_chave_errada_relogio_errado_e_site_sem_chave(self):
        for motivo, k in (("assinatura inválida", {"assinado_com": "outra"}), ("15 min", {"quando": time.time() - 3600}),
                          ("sem a chave", {"chave": ""})):
            with self.assertRaises(Recusado) as e:
                self.conferir(**k)
            self.assertIn(motivo, str(e.exception))

    def test_pedido_sem_data_ou_sem_assinatura(self):
        h = hashlib.sha256(b"x").hexdigest()
        for data, assinatura in ((None, "abc"), ("agora", "abc"), (str(int(time.time())), None)):
            with self.assertRaises(Recusado):
                conferir_assinatura(CHAVE, data, assinatura, h)

    def test_o_coletor_assina_como_o_site_confere(self):
        """O laço do coletor tem a própria conta da assinatura (para não carregar o DuckDB): tem de dar a mesma."""
        self.assertEqual(coletor._assinar(CHAVE, "1797400000", "abc123"), assinar(CHAVE, "1797400000", "abc123"))
        self.assertEqual(coletor.ROTA_SINAL, "/api/coletor/sinal")


class TestSinalConferido(unittest.TestCase):
    def test_so_passa_o_que_o_site_usa(self):
        s = validar_sinal({"agenda": "às 06:30 " * 100, "proxima": "2026-12-16T12:30:00", "intervalo_pedido_min": "15",
                           "andamento": {"inicio": "2026-12-16T10:00:05", "origem": "DROP TABLE", "pedido": -3,
                                         "fase": "<script>", "consultas": 1e99, "total": 32, "esperado": 330.5},
                           "ultimas": [{"inicio": "ontem", "resultado": "feito"}, "lixo",
                                       {"inicio": "2026-12-16T06:30:01", "resultado": "sem_envio"},
                                       {"inicio": "2026-12-16T06:30:01", "resultado": "feito", "data_ref": "16/12",
                                        "tamanho": 37_500_000, "erro": "x" * 900}],
                           "recusado": {"pedido": "7"}, "espera": "nada", "comando": "rm -rf /"})
        self.assertEqual(len(s["agenda"]), 200)
        self.assertEqual(s["intervalo_pedido_min"], 15)  # o texto "15" não é número: vale o padrão
        self.assertEqual((s["andamento"]["origem"], s["andamento"]["pedido"], s["andamento"]["fase"],
                          s["andamento"]["consultas"], s["andamento"]["esperado"]), ("agenda", None, "lendo", None, 330.5))
        self.assertEqual(len(s["ultimas"]), 1)  # sem data, lixo e leitura de teste ficam de fora
        self.assertEqual((s["ultimas"][0]["data_ref"], s["ultimas"][0]["tamanho"], len(s["ultimas"][0]["erro"])),
                         (None, 37_500_000, 300))
        self.assertIsNone(s["recusado"])
        self.assertNotIn("comando", s)

    def test_sinal_que_nao_e_um_objeto(self):
        for corpo in ("texto", ["lista"], None, 5):
            with self.assertRaises(ValueError):
                validar_sinal(corpo)


class TestSincronizacao(BaseBanco):
    def setUp(self):
        super().setUp()
        self.agora = INICIO.astimezone()
        self.cache = SimpleNamespace(info={"banco_copia": "2026-12-16T06:30", "extraido_em": "2026-12-16T06:35:40",
                                           "data_ref": "2026-12-15", "origem": "coletor"},
                                     arquivo=Path("nao-existe") / "cache.duckdb")
        self.sinc = Sincronizacao(self.banco, self.cache, True, agora=lambda: self.agora)
        id_ = self.criar_usuario("chefe", "admin")
        self.chefe = {"id": id_, "login": "chefe", "nome": "Chefe", "papel": "admin"}
        self.vendo = {"id": self.criar_usuario("vendo", paginas=["metas", "sincronizacao"]), "login": "vendo",
                      "nome": "Vendo", "papel": "visualizador", "paginas": ["metas", "sincronizacao"]}

    # --- apoio
    def passar(self, **tempo):
        self.agora += dt.timedelta(**tempo)

    def sinal(self, andamento=None, ultimas=(), **mais) -> dict:
        """Um sinal como o coletor manda (bi/coletor.py montar_sinal), no relógio dos testes."""
        return self.sinc.sinal({"v": 1, "agora": iso(self.agora), "agenda": "às 06:30, 12:30, 19:00 (seg-sab)",
                                "proxima": "2026-12-16T12:30:00", "marco": "2026-12-16T06:30:00",
                                "intervalo_pedido_min": 15, "tempo_maximo_min": 30, "andamento": andamento,
                                "ultimas": list(ultimas), "espera": {"erro": None, "proxima": None}, "recusado": None,
                                **mais})

    def lendo(self, inicio: dt.datetime, origem="agenda", pedido=None, fase="lendo", consultas=14) -> dict:
        return {"inicio": iso(inicio), "origem": origem, "pedido": pedido, "fase": fase, "consultas": consultas,
                "total": 32, "esperado": 330.0}

    def lida(self, inicio: dt.datetime, resultado="feito", origem="agenda", pedido=None, **mais) -> dict:
        fim = inicio + dt.timedelta(seconds=340)
        return {"inicio": iso(inicio), "fim": iso(fim), "origem": origem, "pedido": pedido, "resultado": resultado,
                "erro": None, "extraido_em": iso(inicio + dt.timedelta(seconds=325)), "duracao": 328.7,
                "data_ref": "2026-12-16", "enviado_em": iso(fim) if resultado == "feito" else None,
                "tamanho": 37_500_000 if resultado == "feito" else None, **mais}

    def tela(self, usuario=None) -> dict:
        return self.sinc.situacao(usuario or self.chefe)

    def linhas(self) -> list[tuple]:
        with self.banco.conexao() as con:
            return con.execute("SELECT origem, situacao, erro FROM sincronizacoes ORDER BY id").fetchall()

    # --- o pedido, do clique aos dados
    def test_do_clique_ate_os_dados_novos(self):
        self.assertEqual(self.sinal(), {"ok": True, "pedido": None, "gravacoes": []})
        t = self.tela()
        self.assertEqual((t["situacao"], t["pode_pedir"], t["coletor"]["ligado"], t["historico"]), ("em_dia", True, True, []))
        t = self.sinc.pedir(self.chefe)
        self.assertEqual((t["situacao"], t["andamento"]["fase"], t["andamento"]["origem"], t["andamento"]["pedido_por"],
                          t["pode_pedir"]), ("sincronizando", "aguardando", "pedido", "Chefe", False))
        pedido = t["andamento"]["id"]

        self.passar(seconds=15)  # a volta seguinte do laço do coletor traz o pedido
        self.assertEqual(self.sinal()["pedido"], pedido)
        self.assertEqual(self.sinal()["pedido"], pedido)  # a resposta se perdeu no caminho: ele pergunta de novo
        comeco = self.agora
        self.passar(seconds=10)
        self.assertIsNone(self.sinal(self.lendo(comeco, "pedido", pedido))["pedido"])  # já está nele
        a = self.tela()["andamento"]
        self.assertEqual((a["fase"], a["inicio"], a["esperado"], a["consultas"], a["total"]),
                         ("lendo", iso(comeco), 330.0, 14, 32))

        self.passar(seconds=320)
        self.sinal(self.lendo(comeco, "pedido", pedido, fase="enviando", consultas=32))
        self.assertEqual(self.tela()["andamento"]["fase"], "enviando")
        self.passar(seconds=10)  # o pacote chega: o site troca os dados
        self.sinc.recebido({"extraido_em": iso(comeco + dt.timedelta(seconds=325)), "data_ref": "2026-12-16",
                            "banco_copia": "2026-12-16T10:00", "origem": "coletor"}, 37_500_000)
        t = self.tela()
        self.assertEqual((t["situacao"], t["andamento"]), ("em_dia", None))
        self.sinal(ultimas=[self.lida(comeco, origem="pedido", pedido=pedido)])  # o coletor conta como foi
        h = self.tela()["historico"]
        self.assertEqual(len(h), 1)
        self.assertEqual((h[0]["origem"], h[0]["situacao"], h[0]["pedido_por"], h[0]["inicio"], h[0]["recebido_em"],
                          h[0]["duracao"], h[0]["tamanho"], h[0]["data_ref"], h[0]["erro"]),
                         ("pedido", "feito", "Chefe", iso(comeco), iso(comeco + dt.timedelta(seconds=340)), 328.7,
                          37_500_000, "2026-12-16", None))

    def test_quando_nao_da_para_pedir(self):
        with self.assertRaisesRegex(ValueError, "ainda não deu sinal"):
            self.sinc.pedir(self.chefe)
        self.sinal()
        self.sinc.pedir(self.chefe)
        with self.assertRaisesRegex(ValueError, "já há uma sincronização em andamento"):
            self.sinc.pedir(self.chefe)
        self.assertEqual(self.contar("sincronizacoes"), 1)

    def test_intervalo_minimo_depois_de_uma_leitura(self):
        self.sinal(ultimas=[self.lida(self.agora - dt.timedelta(minutes=10))])  # terminou há 4 min 20 s
        t = self.tela()
        self.assertEqual((t["pode_pedir"], t["libera_em"]), (False, "2026-12-16T10:10:40"))
        self.assertIn("a última leitura terminou às 09:55; dá para pedir outra a partir das 10:10", t["motivo"])
        with self.assertRaisesRegex(ValueError, "a partir das 10:10"):
            self.sinc.pedir(self.chefe)
        self.passar(minutes=11)
        self.sinal(ultimas=[self.lida(INICIO.astimezone() - dt.timedelta(minutes=10))])
        self.assertTrue(self.tela()["pode_pedir"])
        self.sinal(ultimas=[self.lida(INICIO.astimezone() - dt.timedelta(minutes=10))], intervalo_pedido_min=60)
        self.assertFalse(self.tela()["pode_pedir"])  # vale o intervalo que o coletor informa

    def test_leitura_que_falhou_nao_segura_o_pedido(self):
        self.sinal(ultimas=[self.lida(self.agora - dt.timedelta(minutes=3), "falhou", erro="extração: banco fora do ar")])
        self.assertTrue(self.tela()["pode_pedir"])

    def test_so_o_administrador_pede(self):
        self.sinal()
        t = self.tela(self.vendo)
        self.assertEqual((t["admin"], t["pode_pedir"], t["situacao"]), (False, False, "em_dia"))

    def test_coletor_sem_sinal(self):
        self.sinal()
        self.passar(minutes=3)
        t = self.tela()
        self.assertEqual((t["situacao"], t["coletor"]["ligado"], t["pode_pedir"]), ("sem_sinal", False, False))
        self.assertIn("o coletor não dá sinal desde 16/12 às 10:00", t["motivo"])
        self.sinal()
        self.assertEqual(self.tela()["situacao"], "em_dia")

    def test_pedido_que_o_coletor_nao_pega_expira(self):
        self.sinal()
        self.sinc.pedir(self.chefe)
        self.passar(minutes=5, seconds=1)
        t = self.tela()
        self.assertEqual((t["andamento"], t["historico"][0]["situacao"], t["historico"][0]["erro"]),
                         (None, "expirado", EXPIROU))
        self.assertIsNone(self.sinal()["pedido"])  # o coletor voltou: o pedido vencido não é entregue
        self.assertTrue(self.tela()["pode_pedir"])

    def test_o_coletor_recusa_o_pedido(self):
        self.sinal()
        pedido = self.sinc.pedir(self.chefe)["andamento"]["id"]
        self.sinal(recusado={"pedido": pedido, "motivo": "a última leitura terminou às 09:58"})
        self.assertEqual(self.linhas(), [("pedido", "recusado", "a última leitura terminou às 09:58")])
        self.assertIsNone(self.sinal()["pedido"])

    # --- as leituras que o coletor faz sozinho
    def test_leitura_da_agenda(self):
        comeco = self.agora
        self.sinal(self.lendo(comeco))
        t = self.tela()
        self.assertEqual((t["situacao"], t["andamento"]["origem"], t["andamento"]["fase"], t["pode_pedir"]),
                         ("sincronizando", "agenda", "lendo", False))
        self.passar(seconds=335)
        self.sinal(self.lendo(comeco, fase="enviando"))
        self.sinc.recebido({"extraido_em": iso(comeco + dt.timedelta(seconds=325)), "data_ref": "2026-12-16",
                            "banco_copia": "2026-12-16T10:00", "origem": "coletor"}, 37_500_000)
        for _ in range(3):  # o sinal repete as últimas leituras a cada volta: a linha é uma só
            self.sinal(ultimas=[self.lida(comeco)])
        self.assertEqual(self.linhas(), [("agenda", "feito", None)])

    def test_pedido_feito_quando_a_leitura_da_agenda_ja_comecava(self):
        self.sinal()
        pedido = self.sinc.pedir(self.chefe)["andamento"]["id"]
        self.passar(seconds=5)
        self.assertIsNone(self.sinal(self.lendo(self.agora))["pedido"])  # a leitura da agenda atende o pedido
        a = self.tela()["andamento"]
        self.assertEqual((a["id"], a["fase"], a["origem"]), (pedido, "lendo", "pedido"))
        self.assertEqual(self.contar("sincronizacoes"), 1)

    def test_leitura_que_falha_e_o_coletor_tenta_de_novo(self):
        comeco = self.agora
        self.sinal(self.lendo(comeco))
        self.passar(seconds=8)
        erro = "extração: Error while connecting to database"
        self.sinal(ultimas=[self.lida(comeco, "falhou", erro=erro, extraido_em=None, duracao=None)],
                   espera={"erro": erro, "proxima": "2026-12-16T10:10:08"})
        t = self.tela()
        self.assertEqual((t["situacao"], t["coletor"]["erro"], t["coletor"]["nova_tentativa"], t["andamento"]),
                         ("falha", erro, "2026-12-16T10:10:08", None))
        self.assertEqual(self.linhas(), [("agenda", "falhou", erro)])

    def test_coletor_que_para_no_meio_da_leitura(self):
        self.sinal(self.lendo(self.agora))
        self.passar(seconds=40)
        self.sinal()  # voltou sem a leitura e sem contar o fim dela
        self.assertEqual(self.linhas(), [("agenda", "falhou", INTERROMPIDA)])

    def test_envio_pendente_fica_esperando_o_site(self):
        comeco = self.agora - dt.timedelta(minutes=8)
        erro = "envio: sem conexão com o site"
        self.sinal(ultimas=[self.lida(comeco, "envio_pendente", erro=erro)], espera={"erro": erro, "proxima": iso(self.agora)})
        self.sinal(ultimas=[self.lida(comeco, "envio_pendente", erro=erro)], espera={"erro": erro, "proxima": iso(self.agora)})
        self.assertEqual(self.linhas(), [("agenda", "enviando", erro)])
        self.sinc.recebido({"extraido_em": iso(comeco + dt.timedelta(seconds=325)), "data_ref": "2026-12-16",
                            "banco_copia": "2026-12-16T09:52", "origem": "coletor"}, 37_500_000)
        self.assertEqual(self.linhas(), [("agenda", "feito", None)])
        self.sinal(ultimas=[self.lida(comeco, "envio_pendente", erro=erro)])  # um sinal atrasado não desfaz a chegada
        self.assertEqual(self.linhas(), [("agenda", "feito", None)])

    def test_atrasado(self):
        self.agora = INICIO.replace(hour=13).astimezone()  # 13:00, e os dados do site são da leitura das 06:30
        self.sinal(marco="2026-12-16T12:30:00")
        self.assertEqual(self.tela()["situacao"], "atrasado")
        self.cache.info["extraido_em"] = "2026-12-16T12:36:10"
        self.assertEqual(self.tela()["situacao"], "em_dia")
        self.cache.info["extraido_em"] = "2026-12-16T12:20:00"  # um pedido lido 10 min antes do horário vale por ele
        self.assertEqual(self.tela()["situacao"], "em_dia")
        self.cache.info["extraido_em"] = "2026-12-16T12:10:00"
        self.assertEqual(self.tela()["situacao"], "atrasado")
        self.agora = INICIO.replace(hour=12, minute=40).astimezone()  # 10 minutos depois do horário ainda não é atraso
        self.cache.info["extraido_em"] = "2026-12-16T06:35:40"
        self.sinal(marco="2026-12-16T12:30:00")
        self.assertEqual(self.tela()["situacao"], "em_dia")

    # --- pacotes que chegam sem o sinal
    def test_pacote_do_computador_da_empresa_e_do_coletor_sem_sinal(self):
        self.sinc.recebido({"extraido_em": "2026-12-16T09:22:54", "data_ref": "2026-12-15",
                            "banco_copia": "2026-12-16T09:20"}, 41_000_000)
        self.sinc.recebido({"extraido_em": "2026-12-16T06:35:40", "data_ref": "2026-12-15",
                            "banco_copia": "2026-12-16T06:30", "origem": "coletor"}, 37_500_000)
        self.sinc.recebido({"extraido_em": "2026-12-16T06:35:40", "data_ref": "2026-12-15",
                            "banco_copia": "2026-12-16T06:30", "origem": "coletor"}, 37_500_000)  # reenvio do mesmo
        self.assertEqual(self.linhas(), [("pc", "feito", None), ("agenda", "feito", None)])
        h = self.tela()["historico"]
        self.assertEqual([(x["origem"], x["inicio"], x["tamanho"]) for x in h],
                         [("pc", "2026-12-16T09:20:00", 41_000_000), ("agenda", "2026-12-16T06:30:00", 37_500_000)])
        self.assertEqual(self.tela()["situacao"], "sem_sinal")  # os dados são do coletor, e ele ainda não deu sinal

    def test_sem_coletor(self):
        self.cache.info.pop("origem")
        self.assertEqual(self.tela()["situacao"], "sem_coletor")

    def test_apaga_o_que_tem_mais_de_90_dias(self):
        with self.banco.conexao() as con:
            con.execute("INSERT INTO sincronizacoes (origem, situacao, criado_em) VALUES ('agenda', 'feito', %s), "
                        "('agenda', 'feito', %s)", [self.agora - dt.timedelta(days=91), self.agora - dt.timedelta(days=89)])
        self.sinc.recebido({"extraido_em": "2026-12-16T10:00:00", "data_ref": "2026-12-16", "origem": "coletor"}, 1)
        self.assertEqual(self.contar("sincronizacoes"), 2)

    # --- no computador da empresa
    def test_no_pc_nao_ha_sinal_nem_pedido(self):
        local = Sincronizacao(self.banco, self.cache, False)
        self.assertEqual(local.situacao(self.chefe), {"modo": "local", "admin": True, "dados": local._dados()})
        with self.assertRaisesRegex(ValueError, "é pedida no site"):
            local.pedir(self.chefe)
        local.recebido({"extraido_em": "x"}, 1)
        self.assertEqual(self.contar("sincronizacoes"), 0)

    # --- o que o coletor manda é o que o site entende
    def test_o_sinal_montado_pelo_coletor(self):
        agenda = coletor.Agenda(horarios=(dt.time(6, 30), dt.time(12, 30), dt.time(19, 0)), dias=frozenset(range(6)),
                                tempo_maximo=30)
        naive = self.agora.replace(tzinfo=None)
        estado: dict = {"extracao_proxima": None, "erro": None}
        coletor._no_historico(estado, self.lida(self.agora - dt.timedelta(hours=1)))
        andamento = {"inicio": iso(self.agora), "origem": "agenda", "pedido": None, "fase": "lendo", "consultas": 3,
                     "total": 32, "esperado": 328.7}
        self.assertIsNone(self.sinc.sinal(coletor.montar_sinal(agenda, estado, naive, andamento))["pedido"])
        t = self.tela()
        self.assertEqual((t["coletor"]["agenda"], t["coletor"]["proxima"], t["coletor"]["intervalo_pedido_min"]),
                         ("às 06:30, 12:30, 19:00 (seg, ter, qua, qui, sex, sab)", "2026-12-16T12:30:00", 15))
        self.assertEqual((t["andamento"]["fase"], t["andamento"]["consultas"], t["andamento"]["esperado"]),
                         ("lendo", 3, 328.7))
        self.assertEqual(sorted(self.linhas()), [("agenda", "feito", None), ("agenda", "lendo", None)])


if __name__ == "__main__":
    unittest.main()
