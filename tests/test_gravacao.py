"""Gravação no ERP, do lado do site (bi/gravacao.py): quem pode pedir, o pedido (as conferências, um por cliente), a
ordem assinada que vai na resposta do sinal, os resultados que o coletor conta (gravado, já estava, recusado, em uso,
expirado), a situação que a página mostra e o caminho inteiro com o coletor de verdade e um ERP falso.

Usa o cache sintético de tests/apoio.py (cliente 1: R$ 5.000 e 28 DIAS, prazo número 7) e o banco de teste
(BI_TESTE_POSTGRES).
"""
from __future__ import annotations

import configparser
import datetime as dt
import http.client
import json
import logging
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import app
from bi import coletor, fb, fb_gravacao
from bi.conversas import novo_id
from bi.credito import Credito
from bi.gravacao import AVISO_PC, EXPIRA, MUDOU, GravacoesNoERP, validar_do_sinal
from bi.ordem_gravacao import conferir
from bi.reanalise import PADRAO_REGRAS, ConfigCredito, Reanalises, _valida_regras
from bi.sincronizacao import Sincronizacao
from tests.apoio import ES, NOMES, BaseBanco, criar_calc
from tests.test_fb_gravacao import BancoFalso

CHAVE = "chave-de-teste"
INICIO = dt.datetime(2026, 10, 1, 9, 0).astimezone()  # o relógio dos testes; a leitura do cache começou às 07:00


def iso(momento: dt.datetime) -> str:
    """Como o coletor escreve as horas: sem fuso, no horário daqui."""
    return momento.astimezone().replace(tzinfo=None).isoformat(timespec="seconds")


class Base(BaseBanco):
    relogio_de_verdade = False

    def setUp(self):
        super().setUp()
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        self.calc = self.criar_cache()
        self.credito = Credito(self.calc.cache, lambda: dict(NOMES))
        self.config = ConfigCredito(self.banco)
        self.agora = INICIO
        relogio = None if self.relogio_de_verdade else (lambda: self.agora)
        self.reanalises = Reanalises(self.banco, self.credito, ativo=True, config=self.config)
        self.gravacoes = GravacoesNoERP(self.banco, self.credito, self.config, CHAVE, ativo=True, agora=relogio)
        self.gravacoes.reanalises, self.reanalises.gravacoes = self.reanalises, self.gravacoes
        self.sinc = Sincronizacao(self.banco, self.calc.cache, vps=True, agora=relogio)
        self.sinc.gravacoes = self.gravacoes
        self.admin = self.usuario("chefe", "admin")
        self.ana = self.usuario("ana")
        self.bia = self.usuario("bia")
        self.config.salvar({**PADRAO_REGRAS, "gravar_erp": [self.ana["id"]]}, self.admin)

    def criar_cache(self):
        return criar_calc(self.pasta)

    def tearDown(self):
        self.calc.cache._con.close()
        self._tmp.cleanup()
        super().tearDown()

    def usuario(self, login: str, papel: str = "visualizador", paginas=("credito",)) -> dict:
        id_ = self.criar_usuario(login, papel, None if papel == "admin" else list(paginas))
        return {"id": id_, "login": login, "nome": login.title(), "papel": papel, "paginas": list(paginas)}

    def passar(self, segundos: float) -> None:
        self.agora += dt.timedelta(seconds=segundos)

    def registrar(self, liberado=6000, prazo="07 DIAS", cliente=1, quem=None) -> int:
        r = self.reanalises.registrar(quem or self.ana, {
            "chave": novo_id(), "cliente": cliente, "pedido": 6000, "liberado": liberado, "prazo": prazo,
            "justificativa": "Cliente antigo; paga em dia.", "dados_ate": "2026-10-01T08:00:00"})
        return r["id"]

    def gravacao(self, cliente=1, quem=None) -> dict:
        return self.reanalises.listar(cliente, quem or self.ana)["gravacao"]

    def sinal(self, ligada: bool | None = True, resultados=()) -> list[dict]:
        """Um sinal do coletor (ligada None: um coletor que ainda não grava). Devolve as ordens da resposta."""
        corpo = {"agenda": "às 07:00"}
        if ligada is not None:
            corpo["gravacao"] = {"ligada": ligada, "resultados": list(resultados)}
        return self.sinc.sinal(corpo)["gravacoes"]

    def pedir(self, id_decisao: int, quem=None, cliente=1, origem="reanalise", limite=5000.0, prazo="28 DIAS") -> dict:
        return self.gravacoes.pedir(quem or self.ana, {"cliente": cliente, "origem": origem, "id": id_decisao,
                                                       "limite_visto": limite, "prazo_visto": prazo})

    def resultado(self, ordem: dict, resultado: str, **mais) -> dict:
        return {"id": ordem["id"], "pedida_em": ordem["pedida_em"], "resultado": resultado, "em": iso(self.agora), **mais}

    def linha(self, id_: int) -> dict:
        campos = ("situacao", "tentativas", "erro", "codigo", "limite_antes", "id_prazo_antes", "limite_novo",
                  "id_prazo_novo", "prazo_novo", "limite_lido", "id_prazo_lido", "pedido_por_nome", "origem", "id_origem")
        with self.banco.conexao() as con:
            r = con.execute(f"SELECT {', '.join(campos)} FROM credito_gravacoes WHERE id = %s", [id_]).fetchone()
        return dict(zip(campos, r))


class TestQuemPode(Base):
    def test_so_quem_o_administrador_marcou_entre_os_que_tem_a_pagina(self):
        sem_pagina = self.usuario("caio", paginas=("metas",))
        self.config.salvar({**PADRAO_REGRAS, "gravar_erp": [self.ana["id"], sem_pagina["id"]]}, self.admin)
        self.assertTrue(self.gravacoes.pode(self.ana))
        self.assertFalse(self.gravacoes.pode(self.bia))        # tem a página, mas não foi marcada
        self.assertFalse(self.gravacoes.pode(sem_pagina))      # marcado, mas perdeu a página
        self.assertFalse(self.gravacoes.pode(self.admin))      # nem o administrador vem marcado
        self.config.salvar({**PADRAO_REGRAS, "gravar_erp": [self.admin["id"]]}, self.admin)
        self.assertTrue(self.gravacoes.pode(self.admin))
        self.assertFalse(self.gravacoes.pode(self.ana))

    def test_no_pc_ninguem(self):
        pc = GravacoesNoERP(self.banco, self.credito, self.config, CHAVE, ativo=False)
        self.assertFalse(pc.pode(self.ana))
        with self.assertRaises(ValueError) as e:
            pc.pedir(self.ana, {"cliente": 1})
        self.assertEqual(str(e.exception), AVISO_PC)

    def test_a_lista_na_regra_do_credito(self):
        self.assertEqual(_valida_regras({})["gravar_erp"], [])  # a regra salva antes de a gravação existir
        self.assertEqual(_valida_regras({"gravar_erp": [3, 1, 3]})["gravar_erp"], [1, 3])
        for ruim in ("3", [True], [0], [-1], [1.5], ["1"], {"1": 1}, list(range(1, 502))):
            with self.subTest(ruim=ruim), self.assertRaises(ValueError) as e:
                _valida_regras({"gravar_erp": ruim})
            self.assertIn("quem pode gravar no ERP", str(e.exception))


class TestPedido(Base):
    def test_sem_decisao_nao_ha_o_que_gravar(self):
        g = self.gravacao()
        self.assertEqual((g["pode"], g["decisao"], g["situacao"], g["ultimo"]), (True, None, None, None))
        with self.assertRaises(ValueError) as e:
            self.pedir(1)
        self.assertIn("não tem decisão", str(e.exception))

    def test_do_pedido_ao_gravado(self):
        id_ = self.registrar(liberado=6000, prazo="07 DIAS")
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["decisao"]["origem"], g["decisao"]["id"], g["decisao"]["id_prazo"]),
                         ("diferente", "reanalise", id_, 2))
        self.assertEqual(g["erp"], {"limite": 5000.0, "prazo": "28 DIAS", "id_prazo": 7, "fonte": "leitura",
                                    "em": "2026-10-01T07:00"})
        self.assertIn("ainda não deu sinal", g["motivo"])
        self.assertEqual(self.sinal(), [])
        self.assertIsNone(self.gravacao()["motivo"])
        # quem não pode vê a situação, sem saber do coletor
        g = self.gravacao(quem=self.bia)
        self.assertEqual((g["pode"], g["situacao"], g["motivo"]), (False, "diferente", None))

        r = self.pedir(id_)
        g = r["gravacao"]
        self.assertEqual((g["situacao"], g["ultimo"]["situacao"], g["ultimo"]["pedido_por"], g["ultimo"]["da_decisao"]),
                         ("gravando", "aguardando", "Ana", True))
        self.assertEqual(self.linha(r["id"]), {
            "situacao": "aguardando", "tentativas": 0, "erro": None, "codigo": None, "limite_antes": 5000,
            "id_prazo_antes": 7, "limite_novo": 6000, "id_prazo_novo": 2, "prazo_novo": "07 DIAS", "limite_lido": None,
            "id_prazo_lido": None, "pedido_por_nome": "Ana", "origem": "reanalise", "id_origem": id_})

        # a ordem vai na resposta do sinal, assinada, só com os campos
        self.passar(10)
        ordem, = self.sinal()
        self.assertEqual(conferir(CHAVE, ordem, agora=self.agora.timestamp()), {
            "v": 1, "tipo": "limite_prazo", "id": r["id"], "cliente": 1, "limite_antes": 5000.0, "prazo_antes": 7,
            "limite": 6000.0, "prazo": 2, "prazo_nome": "07 DIAS", "pedida_em": int(INICIO.timestamp())})
        self.assertEqual(sorted(set(ordem) - set(conferir(CHAVE, ordem, agora=self.agora.timestamp()))), ["assinatura"])
        ordem_de_novo, = self.sinal()  # enquanto não há resultado, ela segue indo
        self.assertEqual(ordem_de_novo, ordem)

        self.passar(1)
        self.assertEqual(self.sinal(resultados=[self.resultado(ordem, "gravado", limite_lido=5000.0, prazo_lido=7,
                                                               prazo_lido_nome="28 DIAS")]), [])
        linha = self.linha(r["id"])
        self.assertEqual((linha["situacao"], linha["limite_lido"], linha["id_prazo_lido"], linha["erro"]),
                         ("gravado", 5000, 7, None))
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["desfeita"], g["ultimo"]["situacao"]), ("igual", False, "gravado"))
        # o cache ainda é o de antes: a página vale-se do que o coletor gravou até a próxima leitura
        self.assertEqual(g["erp"], {"limite": 6000.0, "prazo": "07 DIAS", "id_prazo": 2, "fonte": "coletor",
                                    "resposta": "gravado", "por": "Ana",
                                    "em": iso(self.agora)})
        self.assertEqual(g["gravada"], {"em": iso(self.agora), "por": "Ana"})
        with self.assertRaises(ValueError) as e:
            self.pedir(id_, limite=6000.0, prazo="07 DIAS")
        self.assertIn("já está", str(e.exception))

    def test_conferencias(self):
        id_ = self.registrar()
        with self.assertRaises(PermissionError):
            self.pedir(id_, quem=self.bia)
        with self.assertRaises(PermissionError):
            self.pedir(id_, quem=self.admin)
        with self.assertRaises(ValueError) as e:  # o coletor ainda não deu sinal
            self.pedir(id_)
        self.assertIn("ainda não deu sinal", str(e.exception))
        self.sinal()
        for mudar, texto in (({"id_decisao": id_ + 1}, MUDOU), ({"origem": "capa"}, MUDOU), ({"limite": 4000.0}, MUDOU),
                             ({"prazo": "07 DIAS"}, MUDOU), ({"limite": None}, MUDOU), ({"cliente": "x"}, "cliente"),
                             ({"cliente": 999}, "não encontrado")):
            with self.subTest(mudar=mudar), self.assertRaises(ValueError) as e:
                self.pedir(**{"id_decisao": id_, **mudar})
            self.assertIn(texto, str(e.exception))
        self.assertEqual(self.contar("credito_gravacoes"), 0)
        self.pedir(id_)
        with self.assertRaises(ValueError) as e:  # um pedido por cliente de cada vez
            self.pedir(id_)
        self.assertIn("já há uma gravação em andamento", str(e.exception))
        self.assertEqual(self.contar("credito_gravacoes"), 1)

    def test_o_coletor_precisa_estar_ligado_e_gravando(self):
        id_ = self.registrar()
        for ligada, texto in ((False, "desligada no coletor"), (None, "falta atualizar o programa")):
            self.sinal(ligada=ligada)
            self.assertIn(texto, self.gravacao()["motivo"])
            with self.assertRaises(ValueError) as e:
                self.pedir(id_)
            self.assertIn(texto, str(e.exception))
        self.sinal()
        self.passar(121)  # mais de 2 minutos sem sinal
        self.assertIn("não dá sinal desde 01/10 às 09:00", self.gravacao()["motivo"])
        with self.assertRaises(ValueError):
            self.pedir(id_)
        self.assertEqual(self.contar("credito_gravacoes"), 0)

    def test_so_a_decisao_mais_recente(self):
        antiga = self.registrar(liberado=5500)
        self.passar(60)
        nova = self.registrar(liberado=7000, prazo="A VISTA")
        self.sinal()
        self.assertEqual(self.gravacao()["decisao"]["id"], nova)
        with self.assertRaises(ValueError) as e:
            self.pedir(antiga)
        self.assertEqual(str(e.exception), MUDOU)
        r = self.pedir(nova)
        linha = self.linha(r["id"])
        self.assertEqual((linha["limite_novo"], linha["id_prazo_novo"], linha["prazo_novo"]), (7000, 3, "A VISTA"))

    def test_capa_mais_nova_que_a_reanalise(self):
        reanalise = {"id": 4, "limite_liberado": 6000.0, "prazo_liberado": "07 DIAS", "feita_em": "2026-10-01T09:00:00",
                     "feita_por": "Ana"}
        capas = [{"id": 9, "limite_concedido": 8000.0, "prazo_concedido": "28 DIAS", "feita_em": "2026-09-20T10:00:00",
                  "feita_por": "Bia"},
                 {"id": 8, "limite_concedido": 9000.0, "prazo_concedido": "A VISTA", "feita_em": "2026-10-02T10:00:00",
                  "feita_por": "Bia"}]  # a capa editada ganha número novo e fica com a data em que foi registrada
        d = GravacoesNoERP._decisao([reanalise], capas)
        self.assertEqual((d["origem"], d["id"], d["limite"], d["prazo"]), ("capa", 8, 9000.0, "A VISTA"))
        self.assertEqual(GravacoesNoERP._decisao([reanalise], capas[:1])["origem"], "reanalise")
        self.assertEqual(GravacoesNoERP._decisao([], capas[:1])["id"], 9)
        self.assertIsNone(GravacoesNoERP._decisao([], []))

    def test_cliente_que_estava_sem_prazo(self):
        id_ = self.registrar(liberado=800, prazo="07 DIAS", cliente=4)  # cliente 4: limite 0 e sem prazo no cadastro
        self.sinal()
        r = self.pedir(id_, cliente=4, limite=0, prazo=None)
        linha = self.linha(r["id"])
        self.assertEqual((linha["limite_antes"], linha["id_prazo_antes"], linha["limite_novo"]), (0, 0, 800))
        ordem, = self.sinal()
        self.assertEqual((ordem["cliente"], ordem["prazo_antes"], ordem["limite_antes"]), (4, 0, 0.0))


class TestRegistrarEGravar(Base):
    """O botão "Registrar reanálise e gravar no ERP": registra e já pede a gravação; se a gravação não puder ser pedida,
    a reanálise fica registrada e a resposta diz o motivo."""

    def junto(self, quem=None, liberado=6000, prazo="07 DIAS", visto=(5000.0, "28 DIAS"), chave=None) -> dict:
        dados = {"chave": chave or novo_id(), "cliente": 1, "pedido": 6000, "liberado": liberado, "prazo": prazo,
                 "justificativa": "Cliente antigo; paga em dia.", "dados_ate": "2026-10-01T08:00:00", "gravar": True,
                 "limite_visto": visto[0], "prazo_visto": visto[1]}
        quem = quem or self.ana
        return self.gravacoes.depois_de_registrar(quem, self.reanalises.registrar(quem, dados), dados)

    def test_registra_e_pede_a_gravacao(self):
        self.sinal()
        r = self.junto()
        self.assertEqual((r["ja_existia"], r["gravar"]["pedido"], r["gravacao"]["situacao"], len(r["reanalises"])),
                         (False, True, "gravando", 1))
        self.assertEqual(r["id"], r["reanalises"][0]["id"])  # o id continua o da reanálise
        linha = self.linha(r["gravar"]["id"])
        self.assertEqual((linha["origem"], linha["id_origem"], linha["limite_antes"], linha["id_prazo_antes"],
                          linha["limite_novo"], linha["id_prazo_novo"], linha["pedido_por_nome"]),
                         ("reanalise", r["id"], 5000, 7, 6000, 2, "Ana"))
        ordem, = self.sinal()
        self.assertEqual((ordem["cliente"], ordem["limite"], ordem["prazo"]), (1, 6000.0, 2))

    def test_cadastro_que_ja_esta_com_o_liberado_so_registra(self):
        self.sinal()
        r = self.junto(liberado=5000, prazo="28 DIAS")
        self.assertEqual((r["gravar"], r["gravacao"]["situacao"]), ({"pedido": False, "igual": True}, "igual"))
        self.assertEqual((self.contar("credito_reanalises"), self.contar("credito_gravacoes")), (1, 0))

    def test_quando_a_gravacao_nao_pode_ser_pedida_a_reanalise_fica_registrada(self):
        casos = [("sem sinal do coletor", {}, "ainda não deu sinal"),
                 ("quem não foi marcado", {"quem": self.bia}, "não inclui gravar"),
                 ("o administrador sem estar marcado", {"quem": self.admin}, "não inclui gravar")]
        for nome, k, texto in casos:
            with self.subTest(caso=nome):
                r = self.junto(**k)
                self.assertEqual((r["gravar"]["pedido"], r["ja_existia"]), (False, False))
                self.assertIn(texto, r["gravar"]["motivo"])
                self.assertEqual(r["reanalises"][0]["id"], r["id"])
        self.sinal()
        r = self.junto(visto=(4000.0, "28 DIAS"))  # a página mostrava outro cadastro
        self.assertEqual(r["gravar"], {"pedido": False, "motivo": MUDOU})
        self.sinal(ligada=False)
        self.assertIn("desligada no coletor", self.junto()["gravar"]["motivo"])
        self.assertEqual((self.contar("credito_reanalises"), self.contar("credito_gravacoes")), (5, 0))
        # o que ficou registrado sem gravar aparece na página do cliente, com o botão de gravar depois
        self.sinal()
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["motivo"], g["indisponivel"]), ("diferente", None, None))

    def test_o_mesmo_envio_repetido_pede_uma_vez_so(self):
        self.sinal()
        chave = novo_id()
        a = self.junto(chave=chave)
        b = self.junto(chave=chave)  # clique duplo, ou a rede repetiu o envio
        self.assertEqual((a["gravar"]["pedido"], b["ja_existia"], b["gravar"]), (True, True, {"pedido": False, "ja_pedido": True}))
        self.assertEqual((self.contar("credito_reanalises"), self.contar("credito_gravacoes")), (1, 1))

    def test_a_pagina_sabe_antes_se_da_para_gravar(self):
        # para o botão do formulário: por que nenhuma gravação pode ser pedida agora (só para quem pode gravar)
        self.assertIn("ainda não deu sinal", self.gravacao()["indisponivel"])
        self.assertIsNone(self.gravacao(quem=self.bia)["indisponivel"])
        self.sinal(ligada=False)
        self.assertIn("desligada no coletor", self.gravacao()["indisponivel"])
        self.sinal()
        self.assertIsNone(self.gravacao()["indisponivel"])
        self.passar(121)
        self.assertIn("não dá sinal desde", self.gravacao()["indisponivel"])


class TestResultados(Base):
    def setUp(self):
        super().setUp()
        self.decisao = self.registrar()
        self.sinal()
        self.pedido = self.pedir(self.decisao)["id"]
        self.ordem, = self.sinal()

    def test_cadastro_em_uso_tenta_de_novo_e_depois_expira(self):
        em_uso = self.resultado(self.ordem, "ocupado", motivo="o cadastro do cliente estava em uso no ERP naquele instante")
        self.assertEqual(len(self.sinal(resultados=[em_uso])), 1)  # a ordem segue indo
        self.sinal(resultados=[em_uso])  # o coletor repete os últimos resultados em todo sinal: conta uma vez
        self.assertEqual((self.linha(self.pedido)["tentativas"], self.linha(self.pedido)["situacao"]), (1, "aguardando"))
        self.passar(20)
        self.sinal(resultados=[self.resultado(self.ordem, "ocupado", motivo="o cadastro do cliente estava em uso")])
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["ultimo"]["tentativas"]), ("gravando", 2))
        self.passar(EXPIRA)
        self.assertEqual(self.sinal(), [])
        linha = self.linha(self.pedido)
        self.assertEqual(linha["situacao"], "expirado")
        self.assertIn("estava em uso (em todas as tentativas, por 3 minutos); nada foi gravado", linha["erro"])
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["ultimo"]["situacao"], g["motivo"]), ("diferente", "expirado", None))
        self.pedir(self.decisao)  # dá para pedir de novo
        self.assertEqual(self.contar("credito_gravacoes"), 2)

    def test_coletor_parado_o_pedido_expira_sozinho(self):
        self.passar(EXPIRA + 1)
        g = self.gravacao()  # sem nenhum sinal: a própria página dá o pedido por vencido
        self.assertEqual((g["situacao"], g["ultimo"]["situacao"]), ("diferente", "expirado"))
        self.assertIn("não atendeu o pedido em 3 minutos", g["ultimo"]["erro"])
        self.assertIn("não dá sinal desde", g["motivo"])

    def test_o_que_aconteceu_no_erp_vale_mesmo_depois_de_expirar(self):
        self.passar(EXPIRA + 1)
        self.assertEqual(self.sinal(), [])
        self.assertEqual(self.linha(self.pedido)["situacao"], "expirado")
        self.sinal(resultados=[self.resultado(self.ordem, "gravado", limite_lido=5000.0, prazo_lido=7)])
        self.assertEqual(self.linha(self.pedido)["situacao"], "gravado")
        self.assertEqual(self.gravacao()["situacao"], "igual")

    def test_pedido_que_expira_depois_de_uma_gravacao_nao_apaga_o_que_o_painel_sabe(self):
        self.sinal(resultados=[self.resultado(self.ordem, "gravado", limite_lido=5000.0, prazo_lido=7)])
        self.passar(60)
        nova = self.registrar(liberado=4000)
        self.sinal()
        self.pedir(nova, limite=6000.0, prazo="07 DIAS")
        self.passar(EXPIRA + 1)
        self.assertEqual(self.sinal(), [])
        g = self.gravacao()
        # o pedido novo venceu sem resposta: o cadastro continua sendo o que o painel gravou antes, e não o da leitura
        self.assertEqual((g["ultimo"]["situacao"], g["erp"]["limite"], g["erp"]["prazo"], g["erp"]["fonte"]),
                         ("expirado", 6000.0, "07 DIAS", "coletor"))
        # e um erro ao gravar também não diz nada do cadastro
        self.pedir(nova, limite=6000.0, prazo="07 DIAS")
        self.sinal(resultados=[self.resultado(self.sinal()[-1], "falhou", motivo="erro ao gravar no ERP, nada foi gravado: x")])
        g = self.gravacao()
        self.assertEqual((g["ultimo"]["situacao"], g["erp"]["limite"], g["erp"]["fonte"]), ("falhou", 6000.0, "coletor"))

    def test_cadastro_que_mudou_no_erp(self):
        mudou = self.resultado(self.ordem, "recusado", codigo="mudou", limite_lido=5500.0, prazo_lido=21,
                               prazo_lido_nome="14 DIAS", motivo="o cadastro do ERP não está mais como estava")
        self.assertEqual(self.sinal(resultados=[mudou]), [])
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["ultimo"]["situacao"], g["ultimo"]["codigo"]), ("diferente", "recusado", "mudou"))
        # a página passa a mostrar o cadastro que o coletor achou, e o pedido novo parte dele
        self.assertEqual(g["erp"], {"limite": 5500.0, "prazo": "14 DIAS", "id_prazo": 21, "fonte": "coletor",
                                    "resposta": "recusado", "por": "Ana",
                                    "em": iso(self.agora)})
        with self.assertRaises(ValueError) as e:
            self.pedir(self.decisao)  # com o cadastro da última leitura, que já não vale
        self.assertEqual(str(e.exception), MUDOU)
        r = self.pedir(self.decisao, limite=5500.0, prazo="14 DIAS")
        linha = self.linha(r["id"])
        self.assertEqual((linha["limite_antes"], linha["id_prazo_antes"], linha["limite_novo"]), (5500, 21, 6000))

    def test_cadastro_que_ja_estava_com_os_valores(self):
        self.sinal(resultados=[self.resultado(self.ordem, "ja_estava", limite_lido=6000.0, prazo_lido=2,
                                              prazo_lido_nome="07 DIAS")])
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["ultimo"]["situacao"], g["erp"]["fonte"], g["gravada"]),
                         ("igual", "ja_estava", "coletor", None))  # o painel não gravou: alguém já tinha mudado lá

    def test_recusado_ou_falhou_diz_o_motivo_e_deixa_pedir_de_novo(self):
        for resultado, mais in (("recusado", {"codigo": "prazo", "motivo": "o prazo 07 DIAS não existe mais no ERP",
                                              "limite_lido": 5000.0, "prazo_lido": 7, "prazo_lido_nome": "28 DIAS"}),
                                ("falhou", {"motivo": "erro ao gravar no ERP, nada foi gravado: x"}),
                                ("recusado", {"codigo": "desligada", "motivo": "a gravação no ERP está desligada no coletor"})):
            with self.subTest(resultado=resultado, mais=mais):
                self.sinal(resultados=[self.resultado(self.ordem, resultado, **mais)])
                g = self.gravacao()
                self.assertEqual((g["situacao"], g["ultimo"]["situacao"], g["ultimo"]["erro"]),
                                 ("diferente", resultado, mais["motivo"]))
                self.assertEqual((g["erp"]["limite"], g["erp"]["prazo"]), (5000.0, "28 DIAS"))
                self.passar(30)
                self.pedido = self.pedir(self.decisao)["id"]
                self.ordem = self.sinal()[-1]

    def test_resultado_de_outro_pedido_nao_vale(self):
        outro_numero = {**self.resultado(self.ordem, "gravado"), "id": self.ordem["id"] + 50}
        outra_hora = {**self.resultado(self.ordem, "gravado"), "pedida_em": self.ordem["pedida_em"] - 86400}
        self.assertEqual(len(self.sinal(resultados=[outro_numero, outra_hora])), 1)
        self.assertEqual(self.linha(self.pedido)["situacao"], "aguardando")
        certo = self.resultado(self.ordem, "gravado", limite_lido=5000.0, prazo_lido=7)
        self.sinal(resultados=[certo])
        self.passar(40)
        # o coletor repete o resultado, e um "em uso" antigo da mesma ordem vem junto: nada muda
        self.sinal(resultados=[certo, self.resultado(self.ordem, "ocupado", motivo="em uso")])
        linha = self.linha(self.pedido)
        self.assertEqual((linha["situacao"], linha["tentativas"]), ("gravado", 0))

    def test_o_que_o_sinal_conta_e_conferido(self):
        self.assertIsNone(validar_do_sinal(None))
        self.assertIsNone(validar_do_sinal("ligada"))
        # o coletor de antes da troca de setor não conta os tipos: só o limite e o prazo
        self.assertEqual(validar_do_sinal({"ligada": "sim"}), {"ligada": False, "resultados": [], "tipos": ["limite_prazo"]})
        self.assertEqual(validar_do_sinal({"tipos": ["setor_funcionario", "apagar_tudo", 3, "limite_prazo"]})["tipos"],
                         ["limite_prazo", "setor_funcionario"])
        boa = self.resultado(self.ordem, "recusado", codigo="mudou " * 20, motivo="x" * 900, limite_lido=1e400,
                             prazo_lido=-3, prazo_lido_nome="28   DIAS")
        ruins = [None, "x", {**boa, "id": "7"}, {**boa, "id": True}, {**boa, "pedida_em": None}, {**boa, "em": "ontem"},
                 {**boa, "resultado": "DROP TABLE"}]
        v = validar_do_sinal({"ligada": True, "resultados": [*ruins, boa], "comando": "x"})
        self.assertEqual((v["ligada"], len(v["resultados"]), sorted(v)), (True, 1, ["ligada", "resultados", "tipos"]))
        r = v["resultados"][0]
        self.assertEqual((len(r["codigo"]), len(r["motivo"]), r["limite_lido"], r["prazo_lido"], r["prazo_lido_nome"]),
                         (20, 400, None, None, "28 DIAS"))
        setor = validar_do_sinal({"resultados": [{**boa, "setor_lido": 7, "setor_lido_nome": " ALMOX  "},
                                                 {**boa, "setor_lido": -1}, {**boa, "setor_lido": "7"}]})["resultados"]
        self.assertEqual([(r["setor_lido"], r["setor_lido_nome"]) for r in setor], [(7, "ALMOX"), (None, None), (None, None)])
        self.assertEqual(len(validar_do_sinal({"resultados": [boa] * 80})["resultados"]), 50)


class TestLeituraSeguinte(Base):
    def gravar(self) -> int:
        id_ = self.registrar()
        self.sinal()
        self.pedir(id_)
        ordem, = self.sinal()
        self.sinal(resultados=[self.resultado(ordem, "gravado", limite_lido=5000.0, prazo_lido=7)])
        return id_

    def nova_leitura(self, limite: float, prazo: str):
        """Uma leitura do ERP depois da gravação, com o cadastro do cliente 1 assim."""
        self.passar(3600)
        self.calc.cache.info["banco_copia"] = iso(self.agora)[:16]
        troca = mock.patch.object(self.credito, "cadastro", return_value={"id": 1, "nome": "MERCADO DO JOAO",
                                                                         "limite": limite, "prazo": prazo})
        troca.start()
        self.addCleanup(troca.stop)

    def test_a_leitura_confirma(self):
        self.gravar()
        self.nova_leitura(6000.0, "07 DIAS")
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["erp"]["fonte"], g["desfeita"], g["gravada"]["por"]),
                         ("igual", "leitura", False, "Ana"))

    def test_mudaram_no_erp_depois_de_o_painel_gravar(self):
        id_ = self.gravar()
        self.nova_leitura(5000.0, "28 DIAS")  # alguém salvou por cima no ERP
        self.sinal()
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["erp"]["fonte"], g["desfeita"], g["motivo"]),
                         ("diferente", "leitura", True, None))
        self.pedir(id_)  # dá para gravar de novo

    def test_decisao_nova_depois_da_gravacao_parte_do_que_foi_gravado(self):
        self.gravar()
        self.passar(60)
        nova = self.registrar(liberado=7000, prazo="A VISTA")
        self.sinal()
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["decisao"]["id"], g["erp"]["limite"], g["erp"]["fonte"], g["ultimo"]["da_decisao"]),
                         ("diferente", nova, 6000.0, "coletor", False))
        r = self.pedir(nova, limite=6000.0, prazo="07 DIAS")
        linha = self.linha(r["id"])
        self.assertEqual((linha["limite_antes"], linha["id_prazo_antes"], linha["id_prazo_novo"]), (6000, 2, 3))


class TestPrazos(Base):
    def test_o_numero_do_prazo_pelo_nome(self):
        self.assertEqual(self.credito.prazo_pelo_nome("07 DIAS"), (2, None))
        self.assertEqual(self.credito.prazo_pelo_nome("7 DIAS"), (51, None))   # outra opção do ERP, com outro nome
        self.assertEqual(self.credito.prazo_pelo_nome(" 14  E 21 DIAS "), (225, None))
        for nome, texto in (("90 DIAS", "não está entre os prazos ativos"), ("45 DIAS", "não está entre os prazos ativos"),
                            ("300 DIAS", "há 2 prazos ativos com o nome 300 DIAS"), (None, "sem prazo")):
            numero, falta = self.credito.prazo_pelo_nome(nome)
            self.assertIsNone(numero)
            self.assertIn(texto, falta)
        self.assertEqual((self.credito.numero_do_prazo(1), self.credito.numero_do_prazo(4)), (7, 0))

    def test_nome_repetido_vale_o_que_mais_clientes_usam(self):
        self.calc.cache._con.close()
        (self.pasta / "outro").mkdir()
        self.calc = criar_calc(self.pasta / "outro", clientes_prazo=[(1, 7), (2, 82), (3, 82), (4, 42)])
        self.credito.cache = self.calc.cache
        self.assertEqual(self.credito.prazo_pelo_nome("300 DIAS"), (82, None))


class TestCacheSemOsNumeros(Base):
    def criar_cache(self):
        return criar_calc(self.pasta, prazos=False)  # o coletor com o código anterior

    def test_a_pagina_diz_o_que_falta(self):
        id_ = self.registrar()
        self.sinal()
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["erp"]["id_prazo"], g["erp"]["limite"]), ("diferente", None, 5000.0))
        self.assertIn("ainda não trazem o número dos prazos", g["motivo"])
        with self.assertRaises(ValueError):
            self.pedir(id_)
        self.assertEqual(self.contar("credito_gravacoes"), 0)


class TestComOColetorDeVerdade(Base):
    """Do clique ao cadastro: o site de verdade, o coletor de verdade (as ordens do laço e o processo que grava) e, no
    lugar do Firebird, o banco falso de tests/test_fb_gravacao.py."""

    relogio_de_verdade = True  # a ordem leva a hora do pedido, e o coletor confere a validade pelo relógio dele

    def setUp(self):
        super().setUp()
        self.erp = BancoFalso({1: [5000.0, 7]}, {7: ("28 DIAS", 0), 2: ("07 DIAS", 0), 3: ("A VISTA", 0)})
        self.ini = configparser.ConfigParser(interpolation=None)
        self.ini.read_dict({"banco": {"arquivo": r"D:\Dados\ERP.GDB", "host": "10.0.0.5", "usuario": "SYSDBA", "senha": "x"},
                            "publicacao": {"modo": "coletor", "enviar_para": "https://bi.exemplo", "chave": CHAVE},
                            "coletor": {"horarios": "07:00"}, "gravacao": {"ligada": "sim"}})

        def processo(comando, input, stdout, timeout):  # no lugar do processo à parte: a mesma função, aqui mesmo
            return SimpleNamespace(stdout=json.dumps(coletor.gravar(self.ini, input.decode("utf-8"))).encode("utf-8"))

        for troca in (mock.patch.object(fb, "_api_carregada", True),
                      mock.patch.object(fb_gravacao.fdb, "connect", side_effect=lambda **k: self.erp),
                      mock.patch.object(coletor.subprocess, "run", processo)):
            troca.start()
            self.addCleanup(troca.stop)
        self.do_laco = coletor._Gravacoes(self.pasta, ["python", "coletor.py", "--gravar"])

    def volta_do_laco(self) -> bool:
        """Uma volta do laço do coletor: o sinal vai, a resposta volta e as ordens dela são atendidas."""
        resposta = self.sinc.sinal({"agenda": "às 07:00", "gravacao": self.do_laco.para_o_sinal(self.ini)})
        return self.do_laco.atender(self.ini, resposta)

    def test_do_clique_ao_cadastro_do_erp(self):
        id_ = self.registrar(liberado=6000, prazo="07 DIAS")
        self.assertFalse(self.volta_do_laco())  # nenhuma ordem ainda
        self.pedir(id_)
        self.assertTrue(self.volta_do_laco())   # a ordem chegou e foi atendida
        self.assertEqual(self.erp.clientes[1], [6000.0, 2])
        self.assertEqual([p for sql, p in self.erp.executados if sql is fb_gravacao.GRAVAR], [(6000.0, 2, 1)])
        self.assertFalse(self.volta_do_laco())  # o resultado vai no sinal seguinte, e a ordem não volta
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["ultimo"]["situacao"], g["erp"]["fonte"]), ("igual", "gravado", "coletor"))
        self.assertFalse(self.volta_do_laco())
        self.assertEqual(len([1 for sql, _ in self.erp.executados if sql is fb_gravacao.GRAVAR]), 1)  # gravou uma vez só

    def test_cadastro_mudado_no_erp_e_recusado_e_o_segundo_pedido_passa(self):
        id_ = self.registrar(liberado=6000, prazo="07 DIAS")
        self.volta_do_laco()
        self.erp.clientes[1] = [5200.0, 3]  # alguém mudou no ERP depois da última leitura
        self.pedir(id_)
        self.volta_do_laco()
        self.volta_do_laco()
        self.assertEqual(self.erp.clientes[1], [5200.0, 3])
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["ultimo"]["codigo"], g["erp"]["limite"], g["erp"]["prazo"]),
                         ("diferente", "mudou", 5200.0, "A VISTA"))
        self.pedir(id_, limite=5200.0, prazo="A VISTA")
        self.volta_do_laco()
        self.volta_do_laco()
        self.assertEqual(self.erp.clientes[1], [6000.0, 2])
        self.assertEqual(self.gravacao()["situacao"], "igual")

    def test_cadastro_em_uso_grava_na_tentativa_seguinte(self):
        id_ = self.registrar(liberado=6000, prazo="07 DIAS")
        self.volta_do_laco()
        self.pedir(id_)
        self.erp.em_uso = True
        self.volta_do_laco()
        self.volta_do_laco()
        self.assertEqual((self.erp.clientes[1], self.gravacao()["situacao"]), ([5000.0, 7], "gravando"))
        self.erp.em_uso = False
        self.volta_do_laco()
        self.volta_do_laco()
        self.assertEqual((self.erp.clientes[1], self.gravacao()["situacao"]), ([6000.0, 2], "igual"))

    def test_gravacao_desligada_no_coletor_nada_chega_ao_erp(self):
        id_ = self.registrar(liberado=6000, prazo="07 DIAS")
        self.volta_do_laco()
        self.pedir(id_)
        self.ini["gravacao"]["ligada"] = "nao"  # desligaram no coletor depois do pedido
        self.volta_do_laco()
        self.volta_do_laco()
        g = self.gravacao()
        self.assertEqual((self.erp.executados, g["ultimo"]["situacao"], g["ultimo"]["codigo"]), ([], "recusado", "desligada"))
        self.assertIn("desligada no coletor", g["motivo"])

    def test_chave_diferente_no_coletor_nada_chega_ao_erp(self):
        id_ = self.registrar(liberado=6000, prazo="07 DIAS")
        self.volta_do_laco()
        self.pedir(id_)
        self.ini["publicacao"]["chave"] = "outra-chave"
        with self.assertLogs("bi.coletor", "WARNING"):
            self.volta_do_laco()
        self.volta_do_laco()
        g = self.gravacao()
        self.assertEqual((self.erp.executados, g["ultimo"]["situacao"], g["ultimo"]["codigo"]), ([], "recusado", "invalida"))
        self.assertIn("assinatura", g["ultimo"]["erro"])


class UsuariosFalsos:
    """Só o que o Manipulador usa: a sessão (o valor do cookie) -> o usuário, e a lista para a tela de configuração."""

    def __init__(self, pessoas):
        self.pessoas = pessoas

    def da_sessao(self, valor):
        return self.pessoas.get(valor)

    def listar(self):
        return [{**p, "ativo": p["login"] != "saiu", "paginas": None if p["papel"] == "admin" else p["paginas"]}
                for p in self.pessoas.values()]


class TestRotas(Base):
    def setUp(self):
        super().setUp()
        nulo = logging.NullHandler()
        logging.getLogger("bi").addHandler(nulo)
        self.addCleanup(logging.getLogger("bi").removeHandler, nulo)
        todos = {"modo": "todos"}
        self.metas = self.usuario("metas", paginas=("metas",))
        self.saiu = self.usuario("saiu")
        pessoas = {u["login"]: {**u, "visoes": [], "escopo": todos} for u in (self.admin, self.ana, self.bia, self.metas,
                                                                                self.saiu)}
        pessoas["edu"] = {**self.usuario("edu"), "visoes": [], "escopo": {"modo": "alguns", "vendedores": [ES]}}
        # os vendedores do acesso de quem vê "só alguns": os próprios códigos (no painel, é o Assistente que resolve)
        assistente = SimpleNamespace(ids_do_escopo=lambda vendedores, equipes: frozenset(vendedores or ()))
        self.app = SimpleNamespace(usuarios=UsuariosFalsos(pessoas), credito=self.credito, reanalises=self.reanalises,
                                   gravacoes=self.gravacoes, config_credito=self.config, vps=True, assistente=assistente)
        manipulador = type("ManipuladorDoTeste", (app.Manipulador,), {"app": self.app})
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), manipulador)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def http(self, caminho: str, quem: str, corpo: dict | None = None):
        for tentativa in range(3):
            con = http.client.HTTPConnection("127.0.0.1", self.servidor.server_address[1], timeout=30)
            try:
                cabecalhos = {"Cookie": f"{app.COOKIE}={quem}"}
                if corpo is None:
                    con.request("GET", caminho, headers=cabecalhos)
                else:
                    con.request("POST", caminho, body=json.dumps(corpo), headers={**cabecalhos,
                                                                                  "Content-Type": "application/json"})
                r = con.getresponse()
                return r.status, json.loads(r.read() or b"null")
            except ConnectionResetError:
                # O servidor recusa o POST de quem não pode (401, 403) sem ler o corpo, e no Windows a conexão às vezes
                # cai antes de a resposta chegar. Esse pedido não fez nada: vale repetir.
                if tentativa == 2:
                    raise
            finally:
                con.close()

    def test_pedir_a_gravacao(self):
        id_ = self.registrar()
        self.sinal()
        corpo = {"cliente": 1, "origem": "reanalise", "id": id_, "limite_visto": 5000.0, "prazo_visto": "28 DIAS"}
        self.assertEqual(self.http("/api/credito/gravar", "ninguem", corpo)[0], 401)
        self.assertEqual(self.http("/api/credito/gravar", "metas", corpo)[0], 403)     # sem a página
        status, d = self.http("/api/credito/gravar", "bia", corpo)                     # com a página, sem a permissão
        self.assertEqual(status, 403)
        self.assertIn("não inclui gravar", d["erro"])
        self.assertEqual(self.http("/api/credito/gravar", "chefe", corpo)[0], 403)     # o administrador não vem marcado
        status, d = self.http("/api/credito/gravar", "ana", {**corpo, "limite_visto": 1.0})
        self.assertEqual(status, 400)
        self.assertIn("mudaram enquanto você conferia", d["erro"])
        self.assertEqual(self.contar("credito_gravacoes"), 0)
        status, d = self.http("/api/credito/gravar", "ana", corpo)
        self.assertEqual((status, d["ok"], d["gravacao"]["situacao"], d["gravacao"]["ultimo"]["pedido_por"]),
                         (200, True, "gravando", "Ana"))
        self.assertEqual(self.contar("credito_gravacoes"), 1)
        # a lista do cliente traz a mesma coisa, para a página acompanhar
        status, d = self.http("/api/credito/reanalises?cliente=1", "bia")
        self.assertEqual((status, d["gravacao"]["situacao"], d["gravacao"]["pode"]), (200, "gravando", False))

    def test_registrar_e_gravar_num_pedido_so(self):
        self.sinal()
        corpo = {"chave": novo_id(), "cliente": 1, "pedido": 6000, "liberado": 6000, "prazo": "07 DIAS",
                 "justificativa": "Cliente antigo; paga em dia.", "dados_ate": "2026-10-01T08:00:00"}
        visto = {"gravar": True, "limite_visto": 5000.0, "prazo_visto": "28 DIAS"}
        # quem não foi marcado: a reanálise é registrada, e a resposta diz por que não foi gravada
        status, d = self.http("/api/credito/reanalise", "bia", {**corpo, **visto})
        self.assertEqual((status, d["ok"], d["gravar"]["pedido"], len(d["reanalises"])), (200, True, False, 1))
        self.assertIn("não inclui gravar", d["gravar"]["motivo"])
        # sem "gravar", nada muda no que a rota já fazia
        status, d = self.http("/api/credito/reanalise", "ana", {**corpo, "chave": novo_id()})
        self.assertEqual((status, "gravar" in d, d["gravacao"]["situacao"]), (200, False, "diferente"))
        self.assertEqual(self.contar("credito_gravacoes"), 0)
        self.passar(60)
        status, d = self.http("/api/credito/reanalise", "ana", {**corpo, "chave": novo_id(), "liberado": 6500, **visto})
        self.assertEqual((status, d["gravar"]["pedido"], d["gravacao"]["situacao"], d["gravacao"]["ultimo"]["limite"]),
                         (200, True, "gravando", 6500.0))
        self.assertEqual((self.contar("credito_reanalises"), self.contar("credito_gravacoes")), (3, 1))
        # o que impede registrar continua impedindo tudo (nada é registrado nem pedido)
        status, d = self.http("/api/credito/reanalise", "ana", {**corpo, "chave": novo_id(), "justificativa": "curta", **visto})
        self.assertEqual(status, 400)
        self.assertEqual((self.contar("credito_reanalises"), self.contar("credito_gravacoes")), (3, 1))

    def test_cliente_fora_do_acesso(self):
        self.config.salvar({**PADRAO_REGRAS, "gravar_erp": [self.ana["id"], self.app.usuarios.pessoas["edu"]["id"]]},
                           self.admin)
        id_ = self.registrar(cliente=2)  # o cliente 2 é de outro vendedor
        self.sinal()
        corpo = {"cliente": 2, "origem": "reanalise", "id": id_, "limite_visto": 2000.0, "prazo_visto": "A VISTA"}
        status, d = self.http("/api/credito/gravar", "edu", corpo)  # marcado, mas o cliente é de outro vendedor
        self.assertEqual(status, 403)
        self.assertIn("não é dos vendedores do seu acesso", d["erro"])
        self.assertEqual(self.contar("credito_gravacoes"), 0)

    def test_a_tela_de_configuracao_lista_quem_tem_a_pagina(self):
        self.assertEqual(self.http("/api/credito/config", "ana")[0], 403)  # só o administrador
        status, d = self.http("/api/credito/config", "chefe")
        self.assertEqual((status, d["ativo"], d["config"]["gravar_erp"]), (200, True, [self.ana["id"]]))
        # quem tem a página de crédito e está ativo, com o administrador; a de Metas e quem foi desligado ficam de fora
        self.assertEqual(sorted((p["login"], p["admin"]) for p in d["pessoas"]),
                         [("ana", False), ("bia", False), ("chefe", True), ("edu", False)])
        novo = {**d["config"], "gravar_erp": [self.bia["id"], self.admin["id"]]}
        status, d = self.http("/api/credito/config", "chefe", {"config": novo})
        self.assertEqual((status, d["config"]["gravar_erp"], len(d["pessoas"])),
                         (200, sorted([self.bia["id"], self.admin["id"]]), 4))
        self.assertTrue(self.gravacoes.pode(self.bia))
        self.assertFalse(self.gravacoes.pode(self.ana))
        self.assertEqual(self.http("/api/credito/config", "chefe", {"config": {**novo, "gravar_erp": ["x"]}})[0], 400)
        self.assertEqual(self.http("/api/credito/config", "ana", {"config": novo})[0], 403)


if __name__ == "__main__":
    unittest.main()
