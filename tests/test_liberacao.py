"""Liberação temporária de limite e prazo (bi/liberacao.py): quando volta (dois dias úteis depois, na mesma hora), o
que a volta desfaz (só o campo que ainda está com o valor temporário), a ida, a volta na hora marcada, o cadastro mudado
no ERP no meio, o coletor parado, a volta que não dá, voltar antes da hora, a gravação definitiva por cima, as
conferências do pedido, as rotas e o caminho inteiro com o coletor de verdade e um ERP falso.

Usa o cache sintético de tests/apoio.py (cliente 1, do ES: R$ 5.000 e 28 DIAS, prazo número 7; cliente 2, da BA:
R$ 2.000 e A VISTA) e o banco de teste (BI_TESTE_POSTGRES). O relógio dos testes começa numa quinta, 01/10/2026 09:00.
"""
from __future__ import annotations

import configparser
import datetime as dt
import http.client
import json
import logging
import threading
import unittest
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from unittest import mock

import app
from bi import coletor, fb, fb_gravacao
from bi.calendario import Calendario
from bi.conversas import NaoEncontrada, novo_id
from bi.gravacao import EXPIRA, MUDOU
from bi.liberacao import (DIAS_UTEIS, NOVA_TENTATIVA, LiberacoesTemporarias, alvo_da_volta, proximo_dia_util,
                          regiao_do_estado, volta_em)
from bi.reanalise import PADRAO_REGRAS
from tests.apoio import ES
from tests.test_fb_gravacao import BancoFalso
from tests.test_gravacao import CHAVE, INICIO, Base as BaseDaGravacao, iso

D = dt.date
DIA = dt.timedelta(days=1)


class TestDiaUtil(unittest.TestCase):
    def quando(self, ano, mes, dia, hora=10, minuto=30, regiao="ES", cal=None):
        feita = dt.datetime(ano, mes, dia, hora, minuto).astimezone()
        return volta_em(feita, cal or Calendario(), regiao).replace(tzinfo=None)

    def test_dois_dias_uteis_depois_na_mesma_hora(self):
        self.assertEqual(DIAS_UTEIS, 2)
        self.assertEqual(self.quando(2026, 12, 15), dt.datetime(2026, 12, 17, 10, 30))  # terça -> quinta
        self.assertEqual(self.quando(2026, 12, 17), dt.datetime(2026, 12, 21, 10, 30))  # quinta -> segunda
        self.assertEqual(self.quando(2026, 12, 18, 16, 0), dt.datetime(2026, 12, 22, 16, 0))  # sexta -> terça
        self.assertEqual(self.quando(2026, 12, 19), dt.datetime(2026, 12, 22, 10, 30))  # sábado -> terça
        self.assertEqual(self.quando(2026, 12, 20), dt.datetime(2026, 12, 22, 10, 30))  # domingo -> terça
        # com outro número de dias (a função aceita), a conta é a mesma
        sexta = dt.datetime(2026, 12, 18, 16, 0).astimezone()
        self.assertEqual(volta_em(sexta, Calendario(), "ES", dias=1).replace(tzinfo=None), dt.datetime(2026, 12, 21, 16, 0))

    def test_feriado_nao_conta(self):
        self.assertEqual(self.quando(2026, 12, 23), dt.datetime(2026, 12, 28, 10, 30))  # quarta: quinta 24, Natal não, segunda 28
        self.assertEqual(self.quando(2026, 12, 24), dt.datetime(2026, 12, 29, 10, 30))  # quinta, véspera do Natal -> terça
        self.assertEqual(self.quando(2026, 10, 9), dt.datetime(2026, 10, 14, 10, 30))   # sexta, com a segunda 12/10 feriado -> quarta

    def test_o_calendario_e_o_do_estado_do_cliente(self):
        # 2 de Julho: só a Bahia para
        self.assertEqual(self.quando(2026, 7, 1, regiao="ES"), dt.datetime(2026, 7, 3, 10, 30))  # quarta -> sexta
        self.assertEqual(self.quando(2026, 7, 1, regiao="BA"), dt.datetime(2026, 7, 6, 10, 30))  # quinta 2 parada: sexta, segunda
        self.assertEqual([regiao_do_estado(uf) for uf in ("BA", " ba ", "ES", "MG", None, "")], ["BA", "BA", "ES", "ES", "ES", "ES"])

    def test_dias_sem_expediente_e_sabado_das_configuracoes(self):
        cal = Calendario([{"data": "2026-12-23", "regiao": "TODAS", "peso": 0, "descricao": "recesso"},
                          {"data": "2026-12-24", "regiao": "ES", "peso": 0.5, "descricao": "meio expediente"}],
                         {"ES": 0, "BA": 1})
        # terça 22: a quarta 23 é recesso; a quinta 24, de meio expediente, conta; depois, a segunda 28
        self.assertEqual(self.quando(2026, 12, 22, cal=cal), dt.datetime(2026, 12, 28, 10, 30))
        self.assertEqual(proximo_dia_util(cal, D(2026, 12, 18), "BA"), D(2026, 12, 19))  # na BA configurada, o sábado conta
        self.assertEqual(proximo_dia_util(cal, D(2026, 12, 18), "ES"), D(2026, 12, 21))


class TestAlvoDaVolta(unittest.TestCase):
    LIB = {"limite_normal": 1700.0, "limite_temporario": 2400.0, "id_prazo_normal": 7, "prazo_normal": "28 DIAS",
           "id_prazo_temporario": 2, "prazo_temporario": "07 DIAS"}

    def alvo(self, limite, id_prazo, prazo, **lib):
        return alvo_da_volta({**self.LIB, **lib}, {"limite": limite, "id_prazo": id_prazo, "prazo": prazo})

    def test_volta_so_o_que_ainda_esta_com_o_temporario(self):
        self.assertEqual(self.alvo(2400.0, 2, "07 DIAS"), {"limite": 1700.0, "id_prazo": 7, "prazo": "28 DIAS",
                                                           "voltou_limite": True, "voltou_prazo": True})
        # alguém mudou o limite no ERP: ele fica; o prazo volta
        self.assertEqual(self.alvo(3000.0, 2, "07 DIAS"), {"limite": 3000.0, "id_prazo": 7, "prazo": "28 DIAS",
                                                           "voltou_limite": False, "voltou_prazo": True})
        self.assertEqual(self.alvo(2400.0, 21, "14 DIAS"), {"limite": 1700.0, "id_prazo": 21, "prazo": "14 DIAS",
                                                            "voltou_limite": True, "voltou_prazo": False})
        a = self.alvo(3000.0, 21, "14 DIAS")
        self.assertEqual((a["voltou_limite"], a["voltou_prazo"], a["limite"], a["id_prazo"]), (False, False, 3000.0, 21))

    def test_o_campo_que_nao_foi_liberado_nao_e_mexido(self):
        so_limite = {"id_prazo_normal": None, "prazo_normal": None, "id_prazo_temporario": None, "prazo_temporario": None}
        self.assertEqual(self.alvo(2400.0, 21, "14 DIAS", **so_limite),
                         {"limite": 1700.0, "id_prazo": 21, "prazo": "14 DIAS", "voltou_limite": True, "voltou_prazo": None})
        so_prazo = {"limite_normal": None, "limite_temporario": None}
        self.assertEqual(self.alvo(9999.0, 2, "07 DIAS", **so_prazo),
                         {"limite": 9999.0, "id_prazo": 7, "prazo": "28 DIAS", "voltou_limite": None, "voltou_prazo": True})


class Base(BaseDaGravacao):
    def setUp(self):
        super().setUp()
        self.liberacoes = LiberacoesTemporarias(self.banco, self.credito, self.gravacoes, None, ativo=True)
        self.gravacoes.liberacoes = self.reanalises.liberacoes = self.liberacoes

    def liberar(self, limite=6000, prazo=None, cliente=1, quem=None, visto=(5000.0, "28 DIAS"), **mais) -> dict:
        return self.liberacoes.liberar(quem or self.ana, {
            "chave": novo_id(), "cliente": cliente, "limite": limite, "prazo": prazo,
            "justificativa": "Pedido 4512 do fim de ano, combinado com o gerente.", "limite_visto": visto[0],
            "prazo_visto": visto[1], **mais})

    def lib(self, id_: int) -> dict:
        campos = ("situacao", "limite_normal", "limite_temporario", "id_prazo_normal", "id_prazo_temporario", "desfecho",
                  "voltou_limite", "voltou_prazo", "volta_em", "tentar_em", "regiao", "feita_por_nome", "encerrada_por_nome")
        with self.banco.conexao() as con:
            r = con.execute(f"SELECT {', '.join(campos)} FROM credito_liberacoes WHERE id = %s", [id_]).fetchone()
        return dict(zip(campos, r))

    def ativa(self, cliente=1, quem=None) -> dict | None:
        return self.reanalises.listar(cliente, quem or self.ana)["liberacoes"]["ativa"]

    def gravado(self, ordem: dict, **lido) -> dict:
        """O resultado "gravado" de uma ordem, como o coletor conta (o que ele achou no cadastro antes de gravar)."""
        return self.resultado(ordem, "gravado", limite_lido=ordem["limite_antes"], prazo_lido=ordem["prazo_antes"], **lido)

    def em_vigor(self, **k) -> int:
        """Uma liberação já gravada no ERP."""
        self.sinal()
        id_ = self.liberar(**k)["id"]
        ordem, = self.sinal()
        self.sinal(resultados=[self.gravado(ordem)])
        self.assertEqual(self.lib(id_)["situacao"], "em_vigor")
        return id_

    def vencer(self, id_: int) -> None:
        """Leva o relógio para logo depois da hora da volta."""
        self.agora = self.lib(id_)["volta_em"] + dt.timedelta(seconds=5)


class TestLiberar(Base):
    def test_so_o_limite_do_pedido_ao_cadastro(self):
        self.sinal()
        previsto = self.reanalises.listar(1, self.ana)["liberacoes"]
        self.assertEqual((previsto["pode"], previsto["ativa"], previsto["historico"], previsto["volta_prevista"]),
                         (True, None, [], "2026-10-05T09:00:00"))  # quinta 09:00 -> segunda 09:00 (dois dias úteis)
        r = self.liberar(limite=6000)
        a = r["liberacoes"]["ativa"]
        self.assertEqual((r["ja_existia"], a["situacao"], a["limite_normal"], a["limite_temporario"], a["prazo_normal"],
                          a["prazo_temporario"], a["feita_por"], a["volta_em"], a["atrasada"]),
                         (False, "gravando", 5000.0, 6000.0, None, None, "Ana", "2026-10-05T09:00:00", False))
        self.assertEqual(self.lib(r["id"])["regiao"], "ES")
        # a ordem leva o limite temporário e o mesmo prazo que já estava
        ordem, = self.sinal()
        self.assertEqual((ordem["cliente"], ordem["limite_antes"], ordem["prazo_antes"], ordem["limite"], ordem["prazo"],
                          ordem["prazo_nome"]), (1, 5000.0, 7, 6000.0, 7, "28 DIAS"))
        self.sinal(resultados=[self.gravado(ordem)])
        a = self.ativa()
        self.assertEqual((a["situacao"], a["desfecho"]), ("em_vigor", None))
        with self.banco.conexao() as con:
            pedido = con.execute("SELECT origem, id_origem, situacao, pedido_por_nome FROM credito_gravacoes").fetchall()
        self.assertEqual(pedido, [("liberacao", r["id"], "gravado", "Ana")])
        # não é reanálise: a decisão mais recente do cliente continua a mesma (nenhuma)
        self.assertEqual((self.gravacao()["decisao"], self.contar("credito_reanalises")), (None, 0))

    def test_so_o_prazo_e_os_dois(self):
        self.sinal()
        r = self.liberar(limite=None, prazo="07 DIAS")
        linha = self.lib(r["id"])
        self.assertEqual((linha["limite_normal"], linha["limite_temporario"], linha["id_prazo_normal"],
                          linha["id_prazo_temporario"]), (None, None, 7, 2))
        ordem, = self.sinal()
        self.assertEqual((ordem["limite_antes"], ordem["limite"], ordem["prazo_antes"], ordem["prazo"], ordem["prazo_nome"]),
                         (5000.0, 5000.0, 7, 2, "07 DIAS"))
        # cliente da Bahia, os dois campos
        r = self.liberar(limite=3000, prazo="07 DIAS", cliente=2, visto=(2000.0, "A VISTA"))
        linha = self.lib(r["id"])
        self.assertEqual((linha["regiao"], linha["limite_normal"], linha["limite_temporario"], linha["id_prazo_normal"],
                          linha["id_prazo_temporario"]), ("BA", 2000, 3000, 3, 2))

    def test_o_que_esta_igual_ao_cadastro_nao_e_liberado(self):
        """O botão manda o limite e o prazo do formulário: vai para o ERP, e volta depois, só o que está diferente."""
        self.sinal()
        r = self.liberar(limite=6000, prazo="28 DIAS")  # o prazo do formulário é o de hoje: só o limite
        linha = self.lib(r["id"])
        self.assertEqual((linha["limite_normal"], linha["limite_temporario"], linha["id_prazo_normal"],
                          linha["id_prazo_temporario"]), (5000, 6000, None, None))
        ordem, = self.sinal()
        self.assertEqual((ordem["limite"], ordem["prazo_antes"], ordem["prazo"]), (6000.0, 7, 7))
        r = self.liberar(limite=2000, prazo="07 DIAS", cliente=2, visto=(2000.0, "A VISTA"))  # o limite é o de hoje: só o prazo
        linha = self.lib(r["id"])
        self.assertEqual((linha["limite_normal"], linha["limite_temporario"], linha["id_prazo_normal"],
                          linha["id_prazo_temporario"]), (None, None, 3, 2))

    def test_conferencias(self):
        with self.assertRaises(PermissionError):
            self.liberar(quem=self.bia)
        with self.assertRaises(PermissionError):
            self.liberar(quem=self.admin)
        with self.assertRaises(ValueError) as e:  # o coletor ainda não deu sinal
            self.liberar()
        self.assertIn("ainda não deu sinal", str(e.exception))
        self.sinal()
        mesmos = "são os mesmos que já estão no cadastro"
        casos = [({"limite": None}, mesmos), ({"limite": ""}, mesmos), ({"limite": 5000}, mesmos),
                 ({"limite": 5000, "prazo": "28 DIAS"}, mesmos), ({"limite": -1}, "digite o limite em reais"),
                 ({"limite": "abc"}, "digite o limite em reais"), ({"limite": None, "prazo": "28 DIAS"}, mesmos),
                 ({"limite": None, "prazo": "99 DIAS"}, "escolha o prazo"), ({"visto": (4000.0, "28 DIAS")}, MUDOU),
                 ({"visto": (5000.0, "07 DIAS")}, MUDOU), ({"justificativa": "curta"}, "justificativa"),
                 ({"justificativa": "x" * 2001}, "passou de 2000"), ({"chave": "nao-e-uuid"}, "expirou"),
                 ({"cliente": "x"}, "escolha um cliente"), ({"cliente": 999}, "não encontrado"),
                 # cliente sem prazo no cadastro: a gravação sempre leva um prazo, e não haveria como voltar
                 ({"cliente": 4, "limite": 500, "visto": (0.0, None)}, "sem prazo no cadastro")]
        for mudar, texto in casos:
            with self.subTest(mudar=mudar), self.assertRaises(ValueError) as e:
                self.liberar(**mudar)
            self.assertIn(texto, str(e.exception))
        self.assertEqual((self.contar("credito_liberacoes"), self.contar("credito_gravacoes")), (0, 0))

    def test_uma_por_cliente_e_o_mesmo_envio_nao_repete(self):
        self.sinal()
        chave = novo_id()
        a = self.liberar(chave=chave)
        b = self.liberar(chave=chave)  # clique duplo
        self.assertEqual((b["ja_existia"], b["id"]), (True, a["id"]))
        with self.assertRaises(ValueError) as e:
            self.liberar(limite=7000)
        self.assertIn("gravação em andamento", str(e.exception))
        ordem, = self.sinal()
        self.sinal(resultados=[self.gravado(ordem)])
        with self.assertRaises(ValueError) as e:  # em vigor: para liberar outro valor, primeiro esta volta
            self.liberar(limite=7000, visto=(6000.0, "28 DIAS"))
        self.assertIn("já está com uma liberação temporária", str(e.exception))
        with self.assertRaises(ValueError):  # a chave de outra pessoa
            self.liberacoes.liberar(self.bia if self.gravacoes.pode(self.bia) else self.ana,
                                    {"chave": chave, "cliente": 2, "limite": 1, "justificativa": "x" * 20})
        self.assertEqual((self.contar("credito_liberacoes"), self.contar("credito_gravacoes")), (1, 1))

    def test_ida_que_o_coletor_nao_grava(self):
        self.sinal()
        id_ = self.liberar()["id"]
        ordem, = self.sinal()
        self.sinal(resultados=[self.resultado(ordem, "recusado", codigo="mudou", limite_lido=5500.0, prazo_lido=7,
                                              prazo_lido_nome="28 DIAS", motivo="o cadastro do ERP não está mais como estava")])
        linha = self.lib(id_)
        self.assertEqual(linha["situacao"], "nao_gravada")
        self.assertIn("não foi gravada no ERP: o cadastro do ERP não está mais como estava", linha["desfecho"])
        d = self.reanalises.listar(1, self.ana)["liberacoes"]
        self.assertEqual((d["ativa"], d["historico"][0]["situacao"]), (None, "nao_gravada"))
        # nada volta depois, e dá para liberar de novo partindo do cadastro que o coletor achou
        self.agora = linha["volta_em"] + DIA
        self.assertEqual(self.sinal(), [])
        self.liberar(visto=(5500.0, "28 DIAS"))
        # a ida que ninguém atende em 3 minutos também não fica em vigor
        self.passar(EXPIRA + 5)
        self.sinal()
        self.assertEqual(self.reanalises.listar(1, self.ana)["liberacoes"]["historico"][0]["situacao"], "nao_gravada")


class TestVolta(Base):
    def test_volta_sozinha_dois_dias_uteis_depois(self):
        id_ = self.em_vigor(limite=6000, prazo="07 DIAS")
        self.assertEqual(self.lib(id_)["volta_em"], INICIO + 4 * DIA)  # quinta 01/10 09:00 -> segunda 05/10 09:00
        self.agora = INICIO + DIA + dt.timedelta(seconds=30)
        self.assertEqual(self.sinal(), [])  # um dia útil depois ainda não é a hora
        self.agora = INICIO + 4 * DIA - dt.timedelta(seconds=30)
        self.assertEqual(self.sinal(), [])  # ainda não é a hora
        self.assertFalse(self.ativa()["atrasada"])
        self.vencer(id_)
        ordem, = self.sinal()
        self.assertEqual((ordem["cliente"], ordem["limite_antes"], ordem["prazo_antes"], ordem["limite"], ordem["prazo"],
                          ordem["prazo_nome"]), (1, 6000.0, 2, 5000.0, 7, "28 DIAS"))
        self.assertEqual(self.ativa()["situacao"], "voltando")
        self.sinal(resultados=[self.gravado(ordem)])
        linha = self.lib(id_)
        self.assertEqual((linha["situacao"], linha["desfecho"], linha["voltou_limite"], linha["voltou_prazo"]),
                         ("encerrada", "o limite voltou ao normal; o prazo voltou ao normal", True, True))
        d = self.reanalises.listar(1, self.ana)["liberacoes"]
        self.assertEqual((d["ativa"], d["historico"][0]["situacao"], d["historico"][0]["encerrada_por"]), (None, "encerrada", None))
        with self.banco.conexao() as con:
            pedidos = con.execute("SELECT origem, situacao, pedido_por_nome FROM credito_gravacoes ORDER BY id").fetchall()
        self.assertEqual(pedidos, [("liberacao", "gravado", "Ana"), ("volta", "gravado", "Painel (volta da liberação temporária)")])
        self.assertEqual(self.sinal(), [])  # acabou: nada mais é pedido

    def test_o_que_alguem_mudou_no_erp_fica_como_esta(self):
        id_ = self.em_vigor(limite=6000, prazo="07 DIAS")
        self.vencer(id_)
        ordem, = self.sinal()
        # o coletor acha o limite mudado por alguém (6.500) e o prazo ainda temporário: recusa e conta o que achou
        self.sinal(resultados=[self.resultado(ordem, "recusado", codigo="mudou", limite_lido=6500.0, prazo_lido=2,
                                              prazo_lido_nome="07 DIAS", motivo="o cadastro mudou")])
        nova = self.sinal()[-1]  # o painel pede de novo, agora partindo do que o coletor achou
        self.assertEqual((nova["limite_antes"], nova["limite"], nova["prazo_antes"], nova["prazo"]), (6500.0, 6500.0, 2, 7))
        self.sinal(resultados=[self.gravado(nova)])
        linha = self.lib(id_)
        self.assertEqual((linha["situacao"], linha["voltou_limite"], linha["voltou_prazo"]), ("encerrada", False, True))
        self.assertEqual(linha["desfecho"], "o limite já tinha sido mudado no ERP e ficou como estava; o prazo voltou ao normal")

    def test_cadastro_todo_mudado_nada_e_desfeito(self):
        id_ = self.em_vigor(limite=6000)
        self.vencer(id_)
        ordem, = self.sinal()
        self.sinal(resultados=[self.resultado(ordem, "recusado", codigo="mudou", limite_lido=8000.0, prazo_lido=7,
                                              prazo_lido_nome="28 DIAS", motivo="o cadastro mudou")])
        linha = self.lib(id_)
        self.assertEqual((linha["situacao"], linha["voltou_limite"]), ("encerrada", False))
        self.assertIn("já não estava com o valor temporário", linha["desfecho"])
        self.assertEqual((self.sinal(), self.contar("credito_gravacoes", "origem = 'volta'")), ([], 1))

    def test_cadastro_que_ja_voltou_a_mao(self):
        id_ = self.em_vigor(limite=6000)
        self.vencer(id_)
        ordem, = self.sinal()
        self.sinal(resultados=[self.resultado(ordem, "ja_estava", limite_lido=5000.0, prazo_lido=7, prazo_lido_nome="28 DIAS")])
        self.assertEqual((self.lib(id_)["situacao"], self.lib(id_)["desfecho"]),
                         ("encerrada", "o cadastro já estava com os valores normais"))

    def test_coletor_parado_a_volta_espera_e_a_pagina_avisa(self):
        id_ = self.em_vigor(limite=6000)
        self.vencer(id_)
        self.passar(15 * 60)
        self.assertEqual(self.sinal(ligada=False), [])  # a gravação foi desligada no coletor
        a = self.ativa()
        self.assertEqual((a["situacao"], a["atrasada"]), ("em_vigor", True))
        self.assertIn("desligada no coletor", a["motivo_do_atraso"])
        self.assertEqual(self.contar("credito_gravacoes", "origem = 'volta'"), 0)
        ordem, = self.sinal()  # ligaram de novo: a volta é pedida no primeiro sinal
        self.sinal(resultados=[self.gravado(ordem)])
        self.assertEqual(self.lib(id_)["situacao"], "encerrada")

    def test_cadastro_em_uso_tenta_de_novo_depois_de_cinco_minutos(self):
        id_ = self.em_vigor(limite=6000)
        self.vencer(id_)
        ordem, = self.sinal()
        self.sinal(resultados=[self.resultado(ordem, "ocupado", motivo="o cadastro do cliente estava em uso no ERP naquele instante")])
        self.passar(EXPIRA + 5)
        self.assertEqual(self.sinal(), [])  # o pedido venceu; o painel espera antes de pedir de novo
        linha = self.lib(id_)
        self.assertEqual(linha["situacao"], "em_vigor")
        self.assertIn("estava em uso", linha["desfecho"])
        self.passar(NOVA_TENTATIVA - 60)
        self.assertEqual(self.sinal(), [])
        self.passar(120)
        nova, = self.sinal()
        self.assertEqual((nova["limite_antes"], nova["limite"]), (6000.0, 5000.0))
        self.assertNotEqual(nova["id"], ordem["id"])
        self.sinal(resultados=[self.gravado(nova)])
        self.assertEqual((self.lib(id_)["situacao"], self.contar("credito_gravacoes", "origem = 'volta'")), ("encerrada", 2))

    def test_erro_ao_gravar_a_volta_tenta_de_novo_sozinho(self):
        id_ = self.em_vigor(limite=6000)
        self.vencer(id_)
        ordem, = self.sinal()
        erro = self.resultado(ordem, "falhou", motivo="erro ao gravar no ERP, nada foi gravado: o banco não respondeu")
        self.assertEqual(self.sinal(resultados=[erro]), [])
        linha = self.lib(id_)
        self.assertEqual(linha["situacao"], "em_vigor")  # não precisa de ninguém: o painel tenta de novo
        self.assertIn("o banco não respondeu", linha["desfecho"])
        self.passar(NOVA_TENTATIVA + 5)
        nova = self.sinal(resultados=[erro])[-1]
        self.assertEqual((nova["limite_antes"], nova["limite"]), (6000.0, 5000.0))
        self.sinal(resultados=[self.gravado(nova)])
        self.assertEqual(self.lib(id_)["situacao"], "encerrada")

    def test_volta_que_nao_se_resolve_sozinha_espera_alguem(self):
        id_ = self.em_vigor(limite=None, prazo="07 DIAS")
        self.vencer(id_)
        ordem, = self.sinal()
        recusa = self.resultado(ordem, "recusado", codigo="prazo", limite_lido=5000.0, prazo_lido=2, prazo_lido_nome="07 DIAS",
                                motivo="o prazo 28 DIAS não existe mais no ERP, está inativo ou mudou de nome")
        self.assertEqual(self.sinal(resultados=[recusa]), [])
        a = self.ativa()
        self.assertEqual(a["situacao"], "problema")
        self.assertIn("não conseguiu voltar ao normal: o prazo 28 DIAS não existe mais", a["desfecho"])
        self.passar(3600)
        self.assertEqual(self.sinal(resultados=[recusa]), [])  # o painel não insiste sozinho
        with self.assertRaises(ValueError):  # nem deixa liberar outra por cima
            self.liberar(limite=7000, visto=(5000.0, "07 DIAS"))
        with self.assertRaises(PermissionError):
            self.liberacoes.resolver(self.bia, id_, "tentar")
        with self.assertRaises(ValueError):
            self.liberacoes.resolver(self.ana, id_, "apagar")
        r = self.liberacoes.resolver(self.ana, id_, "tentar")
        self.assertEqual(r["liberacoes"]["ativa"]["situacao"], "voltando")  # pedida de novo na hora
        nova = self.sinal()[-1]
        self.sinal(resultados=[self.resultado(nova, "recusado", codigo="prazo", motivo="o prazo 28 DIAS não existe mais")])
        r = self.liberacoes.resolver(self.ana, id_, "encerrar")
        d = r["liberacoes"]
        self.assertEqual((d["ativa"], d["historico"][0]["situacao"], d["historico"][0]["encerrada_por"]), (None, "encerrada", "Ana"))
        self.assertIn("dada por resolvida por Ana", d["historico"][0]["desfecho"])
        # o painel não desfez nada: a página não pode dizer que voltou ao normal
        self.assertEqual((d["historico"][0]["voltou_limite"], d["historico"][0]["voltou_prazo"]), (None, None))

    def test_voltar_ao_normal_agora(self):
        id_ = self.em_vigor(limite=6000)
        self.passar(3600)  # bem antes da hora marcada
        with self.assertRaises(PermissionError):
            self.liberacoes.voltar_agora(self.bia, id_)
        with self.assertRaises(NaoEncontrada):
            self.liberacoes.voltar_agora(self.ana, 99999)
        self.sinal()
        r = self.liberacoes.voltar_agora(self.ana, id_)
        self.assertEqual(r["liberacoes"]["ativa"]["situacao"], "voltando")
        ordem, = self.sinal()
        self.assertEqual((ordem["limite_antes"], ordem["limite"]), (6000.0, 5000.0))
        self.sinal(resultados=[self.gravado(ordem)])
        linha = self.lib(id_)
        self.assertEqual((linha["situacao"], linha["encerrada_por_nome"]), ("encerrada", "Ana"))
        with self.banco.conexao() as con:
            self.assertEqual(con.execute("SELECT pedido_por_nome FROM credito_gravacoes WHERE origem = 'volta'").fetchone()[0], "Ana")
        with self.assertRaises(ValueError):  # já voltou
            self.liberacoes.voltar_agora(self.ana, id_)

    def test_voltar_agora_com_o_coletor_parado_fica_para_quando_ele_puder(self):
        id_ = self.em_vigor(limite=6000)
        self.passar(600)  # sem sinal há mais de 2 minutos
        r = self.liberacoes.voltar_agora(self.ana, id_)
        self.assertEqual((r["liberacoes"]["ativa"]["situacao"], self.contar("credito_gravacoes", "origem = 'volta'")), ("em_vigor", 0))
        ordem, = self.sinal()
        self.assertEqual(ordem["limite"], 5000.0)


class TestComADecisaoDefinitiva(Base):
    def test_gravacao_definitiva_por_cima_encerra_e_nada_volta(self):
        id_ = self.em_vigor(limite=6000)
        self.passar(600)
        self.sinal()
        dados = {"chave": novo_id(), "cliente": 1, "pedido": 7000, "liberado": 7000, "prazo": "07 DIAS",
                 "justificativa": "Aumento definitivo aprovado.", "dados_ate": "2026-10-01T08:00:00", "gravar": True,
                 "limite_visto": 6000.0, "prazo_visto": "28 DIAS"}
        r = self.gravacoes.depois_de_registrar(self.ana, self.reanalises.registrar(self.ana, dados), dados)
        # pedida, ainda não confirmada: a liberação continua em vigor
        self.assertEqual((r["gravar"]["pedido"], r["liberacoes"]["ativa"]["situacao"]), (True, "em_vigor"))
        ordem, = self.sinal()
        self.assertEqual((ordem["limite_antes"], ordem["limite"], ordem["prazo"]), (6000.0, 7000.0, 2))
        self.assertEqual(self.lib(id_)["situacao"], "em_vigor")
        self.sinal(resultados=[self.gravado(ordem)])  # o coletor gravou a decisão definitiva: a liberação acaba
        linha = self.lib(id_)
        self.assertEqual(linha["situacao"], "encerrada")
        self.assertIn("substituída por uma gravação definitiva", linha["desfecho"])
        self.assertIsNone(self.ativa())
        self.agora = linha["volta_em"] + DIA
        self.assertEqual((self.sinal(), self.contar("credito_gravacoes", "origem = 'volta'")), ([], 0))

    def definitiva(self, liberado=7000, visto=6000.0) -> dict:
        dados = {"chave": novo_id(), "cliente": 1, "pedido": liberado, "liberado": liberado, "prazo": "07 DIAS",
                 "justificativa": "Aumento definitivo aprovado.", "dados_ate": "2026-10-01T08:00:00", "gravar": True,
                 "limite_visto": visto, "prazo_visto": "28 DIAS"}
        return self.gravacoes.depois_de_registrar(self.ana, self.reanalises.registrar(self.ana, dados), dados)

    def test_gravacao_definitiva_que_nao_e_feita_a_liberacao_continua_e_volta_na_hora(self):
        id_ = self.em_vigor(limite=6000)
        self.sinal()
        self.assertTrue(self.definitiva()["gravar"]["pedido"])
        ordem, = self.sinal()
        self.sinal(resultados=[self.resultado(ordem, "falhou", motivo="erro ao gravar no ERP, nada foi gravado: x")])
        self.assertEqual(self.lib(id_)["situacao"], "em_vigor")  # nada foi gravado: a liberação segue
        self.vencer(id_)
        volta, = self.sinal()
        self.assertEqual((volta["limite_antes"], volta["limite"], volta["prazo"]), (6000.0, 5000.0, 7))
        self.sinal(resultados=[self.gravado(volta)])
        self.assertEqual((self.lib(id_)["situacao"], self.lib(id_)["desfecho"]), ("encerrada", "o limite voltou ao normal"))

    def test_gravacao_definitiva_tambem_encerra_a_que_esperava_alguem(self):
        id_ = self.em_vigor(limite=None, prazo="07 DIAS")
        self.vencer(id_)
        ordem, = self.sinal()
        self.sinal(resultados=[self.resultado(ordem, "recusado", codigo="prazo", limite_lido=5000.0, prazo_lido=2,
                                              prazo_lido_nome="07 DIAS", motivo="o prazo 28 DIAS não existe mais no ERP")])
        self.assertEqual(self.lib(id_)["situacao"], "problema")
        dados = {"chave": novo_id(), "cliente": 1, "pedido": 5500, "liberado": 5500, "prazo": "A VISTA",
                 "justificativa": "Decisão nova, de vez.", "dados_ate": "2026-10-01T08:00:00", "gravar": True,
                 "limite_visto": 5000.0, "prazo_visto": "07 DIAS"}
        r = self.gravacoes.depois_de_registrar(self.ana, self.reanalises.registrar(self.ana, dados), dados)
        self.assertTrue(r["gravar"]["pedido"])
        nova = self.sinal()[-1]
        self.sinal(resultados=[self.gravado(nova)])
        linha = self.lib(id_)
        self.assertEqual(linha["situacao"], "encerrada")
        self.assertIn("substituída por uma gravação definitiva", linha["desfecho"])
        with self.assertRaises(ValueError):  # não há mais o que tentar
            self.liberacoes.resolver(self.ana, id_, "tentar")

    def test_reanalise_que_libera_o_proprio_valor_temporario_torna_o_definitivo(self):
        id_ = self.em_vigor(limite=6000)
        self.sinal()
        dados = {"chave": novo_id(), "cliente": 1, "pedido": 6000, "liberado": 6000, "prazo": "28 DIAS",
                 "justificativa": "O limite de 6 mil fica de vez.", "dados_ate": "2026-10-01T08:00:00", "gravar": True,
                 "limite_visto": 6000.0, "prazo_visto": "28 DIAS"}
        r = self.gravacoes.depois_de_registrar(self.ana, self.reanalises.registrar(self.ana, dados), dados)
        self.assertEqual((r["gravar"], r["liberacoes"]["ativa"]), ({"pedido": False, "igual": True}, None))
        self.assertIn("virou definitivo", self.lib(id_)["desfecho"])
        self.agora = self.lib(id_)["volta_em"] + DIA
        self.assertEqual(self.sinal(), [])

    def test_so_registrar_nao_mexe_na_liberacao(self):
        id_ = self.em_vigor(limite=6000)
        self.registrar(liberado=7000)
        self.assertEqual((self.lib(id_)["situacao"], self.ativa()["situacao"]), ("em_vigor", "em_vigor"))


class TestUmTemporarioEOutroDeVez(Base):
    """Os botões "apenas limite" e "apenas prazo": só esse campo é temporário; o outro campo do formulário, se for
    diferente do cadastro, fica de vez (registrado como reanálise), e os dois vão ao ERP numa gravação só."""

    def misto(self, temporario, limite, prazo, **mais) -> dict:
        return self.liberar(limite=limite, prazo=prazo, temporario=temporario, pedido=limite, dados_ate="2026-10-01T08:00:00",
                            **mais)

    def contagens(self) -> tuple:
        return (self.contar("credito_liberacoes"), self.contar("credito_reanalises"), self.contar("credito_gravacoes"))

    def test_apenas_prazo_o_limite_do_formulario_fica_de_vez(self):
        self.sinal()
        r = self.misto("prazo", 8000, "07 DIAS")
        rea = r["reanalises"][0]  # a reanálise registrada junto: o limite novo, com o prazo de hoje (o que vale depois da volta)
        self.assertEqual((rea["id"], rea["limite_liberado"], rea["prazo_liberado"], rea["feita_por"]),
                         (r["reanalise"], 8000.0, "28 DIAS", "Ana"))
        linha = self.lib(r["id"])
        self.assertEqual((linha["limite_normal"], linha["limite_temporario"], linha["id_prazo_normal"],
                          linha["id_prazo_temporario"]), (None, None, 7, 2))
        ordem, = self.sinal()  # uma gravação só leva o limite de vez e o prazo temporário
        self.assertEqual((ordem["limite_antes"], ordem["prazo_antes"], ordem["limite"], ordem["prazo"]), (5000.0, 7, 8000.0, 2))
        self.sinal(resultados=[self.gravado(ordem)])
        self.assertEqual(self.ativa()["situacao"], "em_vigor")
        self.vencer(r["id"])
        volta, = self.sinal()  # só o prazo volta: o limite novo fica
        self.assertEqual((volta["limite_antes"], volta["prazo_antes"], volta["limite"], volta["prazo"]), (8000.0, 2, 8000.0, 7))
        self.sinal(resultados=[self.gravado(volta)])
        self.assertEqual((self.lib(r["id"])["situacao"], self.lib(r["id"])["desfecho"]), ("encerrada", "o prazo voltou ao normal"))
        g = self.gravacao()  # o cadastro ficou com a decisão registrada
        self.assertEqual((g["situacao"], g["decisao"]["id"], g["erp"]["limite"], g["erp"]["prazo"]),
                         ("igual", r["reanalise"], 8000.0, "28 DIAS"))
        self.assertEqual(self.contagens(), (1, 1, 2))
        self.assertEqual(self.sinal(), [])

    def test_apenas_limite_o_prazo_do_formulario_fica_de_vez(self):
        self.sinal()
        r = self.misto("limite", 8000, "07 DIAS")
        rea = r["reanalises"][0]  # a reanálise mantém o limite de hoje e muda o prazo
        self.assertEqual((rea["id"], rea["limite_liberado"], rea["prazo_liberado"]), (r["reanalise"], 5000.0, "07 DIAS"))
        linha = self.lib(r["id"])
        self.assertEqual((linha["limite_normal"], linha["limite_temporario"], linha["id_prazo_normal"],
                          linha["id_prazo_temporario"]), (5000, 8000, None, None))
        ordem, = self.sinal()
        self.assertEqual((ordem["limite_antes"], ordem["prazo_antes"], ordem["limite"], ordem["prazo"]), (5000.0, 7, 8000.0, 2))
        self.sinal(resultados=[self.gravado(ordem)])
        self.vencer(r["id"])
        volta, = self.sinal()  # só o limite volta: o prazo novo fica
        self.assertEqual((volta["limite_antes"], volta["prazo_antes"], volta["limite"], volta["prazo"]), (8000.0, 2, 5000.0, 2))
        self.sinal(resultados=[self.gravado(volta)])
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["erp"]["limite"], g["erp"]["prazo"]), ("igual", 5000.0, "07 DIAS"))
        self.assertEqual(self.lib(r["id"])["desfecho"], "o limite voltou ao normal")

    def test_sem_nada_de_vez_nao_ha_reanalise(self):
        self.sinal()
        r = self.misto("prazo", 5000, "07 DIAS")  # o limite do formulário é o do cadastro: só o prazo, temporário
        self.assertEqual((r["reanalise"], self.lib(r["id"])["id_prazo_temporario"], self.lib(r["id"])["limite_temporario"]),
                         (None, 2, None))
        r = self.misto("limite", 3000, "A VISTA", cliente=2, visto=(2000.0, "A VISTA"))  # o prazo é o do cadastro
        self.assertEqual((r["reanalise"], self.lib(r["id"])["limite_temporario"], self.lib(r["id"])["id_prazo_temporario"]),
                         (None, 3000, None))
        r = self.misto("os_dois", 1500, "28 DIAS", cliente=3, visto=(1000.0, "07 DIAS"))  # os dois temporários
        self.assertEqual((r["reanalise"], self.lib(r["id"])["limite_temporario"], self.lib(r["id"])["id_prazo_temporario"]),
                         (None, 1500, 7))
        self.assertEqual(self.contagens(), (3, 0, 3))

    def test_o_campo_temporario_tem_de_ser_diferente_do_cadastro(self):
        self.sinal()
        for temporario, limite, prazo, texto in (("limite", 5000, "07 DIAS", "não há limite para liberar temporariamente"),
                                                 ("prazo", 8000, "28 DIAS", "não há prazo para liberar temporariamente"),
                                                 ("os_dois", 5000, "28 DIAS", "são os mesmos que já estão no cadastro"),
                                                 ("tudo", 8000, "07 DIAS", "escolha o que fica temporário")):
            with self.subTest(temporario=temporario), self.assertRaises(ValueError) as e:
                self.misto(temporario, limite, prazo)
            self.assertIn(texto, str(e.exception))
        self.assertEqual(self.contagens(), (0, 0, 0))

    def test_aumento_de_vez_dentro_do_prazo_minimo_nao_passa_e_nada_e_feito(self):
        self.config.salvar({**self.config.atual(), "intervalo_reanalise_dias": 30}, self.admin)
        self.registrar(liberado=5000, prazo="28 DIAS")  # uma reanálise de hoje abre o prazo mínimo
        self.sinal()
        with self.assertRaises(ValueError) as e:  # "apenas prazo": o limite de 8.000 ficaria de vez, e é aumento
            self.misto("prazo", 8000, "07 DIAS")
        self.assertIn("prazo mínimo entre reanálises", str(e.exception))
        self.assertEqual(self.contagens(), (0, 1, 0))
        # o limite temporário não entra no prazo mínimo: aqui o que fica de vez é o prazo, e não é aumento
        r = self.misto("limite", 8000, "07 DIAS")
        self.assertIsNotNone(r["reanalise"])
        self.assertEqual(self.contagens(), (1, 2, 1))

    def test_o_mesmo_envio_de_novo_nao_repete_a_liberacao_nem_a_reanalise(self):
        self.sinal()
        chave = novo_id()
        a = self.misto("prazo", 8000, "07 DIAS", chave=chave)
        b = self.misto("prazo", 8000, "07 DIAS", chave=chave)  # clique duplo
        self.assertEqual((b["ja_existia"], b["id"]), (True, a["id"]))
        self.assertEqual(self.contagens(), (1, 1, 1))

    def test_sem_o_parecer_a_parte_de_vez_nao_e_registrada_e_nada_e_feito(self):
        self.sinal()
        with self.assertRaises(ValueError) as e:  # a reanálise precisa do limite analisado no parecer
            self.liberar(limite=8000, prazo="07 DIAS", temporario="prazo", dados_ate="2026-10-01T08:00:00")
        self.assertIn("analise o limite pedido", str(e.exception))
        with self.assertRaises(ValueError):  # e dos dados que a página mostrava
            self.liberar(limite=8000, prazo="07 DIAS", temporario="prazo", pedido=8000, dados_ate="2026-09-30T08:00:00")
        self.assertEqual(self.contagens(), (0, 0, 0))

    def test_se_a_liberacao_nao_entra_a_reanalise_fica_e_a_resposta_diz(self):
        self.sinal()
        chave, de_verdade = novo_id(), self.gravacoes.inserir

        def recusa(*a, **k):
            raise ValueError("já há uma gravação em andamento para este cliente")

        self.gravacoes.inserir = recusa  # outra gravação do cliente entrou no mesmo instante
        try:
            with self.assertRaises(ValueError) as e:
                self.misto("prazo", 8000, "07 DIAS", chave=chave)
        finally:
            self.gravacoes.inserir = de_verdade
        self.assertIn("a reanálise foi registrada, mas a liberação temporária não", str(e.exception))
        self.assertIn("gravação em andamento", str(e.exception))
        self.assertEqual(self.contagens(), (0, 1, 0))
        # a decisão registrada fica para gravar pelo botão de sempre
        g = self.gravacao()
        self.assertEqual((g["situacao"], g["decisao"]["limite"], g["decisao"]["prazo"]), ("diferente", 8000.0, "28 DIAS"))


class UsuariosFalsos:
    def __init__(self, pessoas):
        self.pessoas = pessoas

    def da_sessao(self, valor):
        return self.pessoas.get(valor)


class TestRotas(Base):
    def setUp(self):
        super().setUp()
        nulo = logging.NullHandler()
        logging.getLogger("bi").addHandler(nulo)
        self.addCleanup(logging.getLogger("bi").removeHandler, nulo)
        pessoas = {u["login"]: {**u, "visoes": [], "escopo": {"modo": "todos"}} for u in (self.admin, self.ana, self.bia)}
        pessoas["edu"] = {**self.usuario("edu"), "visoes": [], "escopo": {"modo": "alguns", "vendedores": [ES]}}
        self.config.salvar({**PADRAO_REGRAS, "gravar_erp": [self.ana["id"], pessoas["edu"]["id"]]}, self.admin)
        assistente = SimpleNamespace(ids_do_escopo=lambda vendedores, equipes: frozenset(vendedores or ()))
        self.app = SimpleNamespace(usuarios=UsuariosFalsos(pessoas), credito=self.credito, reanalises=self.reanalises,
                                   gravacoes=self.gravacoes, liberacoes=self.liberacoes, config_credito=self.config,
                                   vps=True, assistente=assistente)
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
            except ConnectionResetError:  # o servidor recusou sem ler o corpo e o Windows cortou a conexão: vale repetir
                if tentativa == 2:
                    raise
            finally:
                con.close()

    def test_liberar_voltar_e_a_lista(self):
        self.sinal()
        corpo = {"chave": novo_id(), "cliente": 1, "limite": 6000, "prazo": "", "limite_visto": 5000.0,
                 "prazo_visto": "28 DIAS", "justificativa": "Pedido 4512 do fim de ano."}
        self.assertEqual(self.http("/api/credito/liberacao", "ninguem", corpo)[0], 401)
        status, d = self.http("/api/credito/liberacao", "bia", corpo)  # tem a página, não foi marcada
        self.assertEqual(status, 403)
        self.assertIn("não inclui gravar", d["erro"])
        self.assertEqual(self.http("/api/credito/liberacao", "ana", {**corpo, "limite": ""})[0], 400)
        status, d = self.http("/api/credito/liberacao", "edu", {**corpo, "cliente": 2, "limite_visto": 2000.0,
                                                                 "prazo_visto": "A VISTA"})  # cliente de outro vendedor
        self.assertEqual(status, 403)
        status, d = self.http("/api/credito/liberacao", "ana", corpo)
        self.assertEqual((status, d["ok"], d["liberacoes"]["ativa"]["situacao"]), (200, True, "gravando"))
        id_ = d["id"]
        ordem, = self.sinal()
        self.sinal(resultados=[self.gravado(ordem)])
        # quem tem a página e não pode gravar vê a liberação na página do cliente
        status, d = self.http("/api/credito/reanalises?cliente=1", "bia")
        a = d["liberacoes"]["ativa"]
        self.assertEqual((status, d["liberacoes"]["pode"], a["id"], a["situacao"], a["limite_temporario"]),
                         (200, False, id_, "em_vigor", 6000.0))
        self.assertEqual(self.http("/api/credito/liberacao/voltar", "bia", {"id": id_})[0], 403)
        self.assertEqual(self.http("/api/credito/liberacao/voltar", "ana", {"id": 9999})[0], 404)
        status, d = self.http("/api/credito/liberacao/voltar", "ana", {"id": id_})
        self.assertEqual((status, d["liberacoes"]["ativa"]["situacao"]), (200, "voltando"))
        self.assertEqual(self.http("/api/credito/liberacao/resolver", "ana", {"id": id_, "como": "encerrar"})[0], 400)

    def test_apenas_prazo_pela_rota_registra_a_reanalise_junto(self):
        self.sinal()
        corpo = {"chave": novo_id(), "cliente": 1, "limite": 8000, "prazo": "07 DIAS", "limite_visto": 5000.0,
                 "prazo_visto": "28 DIAS", "justificativa": "Limite novo de vez; prazo menor só nesta venda.",
                 "temporario": "prazo", "pedido": 8000, "dados_ate": "2026-10-01T08:00:00"}
        self.assertEqual(self.http("/api/credito/liberacao", "bia", corpo)[0], 403)  # não pode gravar: nada é registrado
        self.assertEqual(self.contar("credito_reanalises"), 0)
        status, d = self.http("/api/credito/liberacao", "ana", corpo)
        self.assertEqual((status, d["ok"], d["liberacoes"]["ativa"]["prazo_temporario"], d["liberacoes"]["ativa"]["limite_temporario"]),
                         (200, True, "07 DIAS", None))
        self.assertEqual((d["reanalise"], d["reanalises"][0]["limite_liberado"], d["reanalises"][0]["prazo_liberado"]),
                         (d["reanalises"][0]["id"], 8000.0, "28 DIAS"))
        self.assertEqual(self.http("/api/credito/liberacao", "ana", {**corpo, "chave": novo_id(), "temporario": "nenhum"})[0], 400)

    def test_liberacao_de_cliente_fora_do_acesso_nao_existe_para_a_pessoa(self):
        dele = self.em_vigor(limite=6000)  # o cliente 1 é do vendedor do acesso do Edu
        outra = self.em_vigor(limite=3000, cliente=2, visto=(2000.0, "A VISTA"))  # o cliente 2, não
        self.assertEqual(self.http("/api/credito/liberacao/voltar", "edu", {"id": outra})[0], 404)
        self.assertEqual(self.http("/api/credito/liberacao/resolver", "edu", {"id": outra, "como": "encerrar"})[0], 404)
        self.assertEqual(self.lib(outra)["situacao"], "em_vigor")
        status, d = self.http("/api/credito/liberacao/voltar", "edu", {"id": dele})
        self.assertEqual((status, d["liberacoes"]["ativa"]["situacao"]), (200, "voltando"))


class TestComOColetorDeVerdade(Base):
    """A ida e a volta com o coletor de verdade (as ordens do laço e o processo que grava) e, no lugar do Firebird, o
    banco falso de tests/test_fb_gravacao.py."""

    relogio_de_verdade = True  # o coletor confere a validade da ordem pelo relógio dele

    def setUp(self):
        super().setUp()
        self.erp = BancoFalso({1: [5000.0, 7]}, {7: ("28 DIAS", 0), 2: ("07 DIAS", 0), 3: ("A VISTA", 0)})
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

    def chegou_a_hora(self, id_: int) -> None:
        """O dia útil passou: a hora da volta fica para trás (o relógio aqui é o de verdade)."""
        with self.banco.conexao() as con:
            con.execute("UPDATE credito_liberacoes SET volta_em = now() - interval '5 seconds' WHERE id = %s", [id_])

    def test_vai_e_volta_no_cadastro_do_erp(self):
        self.volta_do_laco()
        id_ = self.liberar(limite=6000, prazo="07 DIAS")["id"]
        self.assertTrue(self.volta_do_laco())
        self.assertEqual(self.erp.clientes[1], [6000.0, 2])  # o temporário está no ERP
        self.assertFalse(self.volta_do_laco())
        self.assertEqual((self.lib(id_)["situacao"], self.erp.clientes[1]), ("em_vigor", [6000.0, 2]))
        self.chegou_a_hora(id_)
        self.assertTrue(self.volta_do_laco())   # o painel pede a volta e o coletor grava
        self.assertEqual(self.erp.clientes[1], [5000.0, 7])
        self.volta_do_laco()
        linha = self.lib(id_)
        self.assertEqual((linha["situacao"], linha["desfecho"]), ("encerrada", "o limite voltou ao normal; o prazo voltou ao normal"))
        self.assertFalse(self.volta_do_laco())
        self.assertEqual(len([1 for sql, _ in self.erp.executados if sql is fb_gravacao.GRAVAR]), 2)  # a ida e a volta

    def test_apenas_prazo_o_limite_fica_e_o_prazo_volta_no_cadastro_do_erp(self):
        self.volta_do_laco()
        dados_ate = self.reanalises.listar(1, self.ana)["dados_ate"]
        r = self.liberar(limite=8000, prazo="07 DIAS", temporario="prazo", pedido=8000, dados_ate=dados_ate)
        self.assertTrue(self.volta_do_laco())
        self.assertEqual(self.erp.clientes[1], [8000.0, 2])  # uma gravação só: o limite de vez e o prazo temporário
        self.volta_do_laco()
        self.chegou_a_hora(r["id"])
        self.assertTrue(self.volta_do_laco())
        self.assertEqual(self.erp.clientes[1], [8000.0, 7])  # o prazo voltou; o limite ficou
        self.volta_do_laco()
        self.assertEqual((self.lib(r["id"])["situacao"], self.gravacao()["situacao"]), ("encerrada", "igual"))
        self.assertEqual(len([1 for sql, _ in self.erp.executados if sql is fb_gravacao.GRAVAR]), 2)

    def test_limite_mudado_no_erp_durante_a_liberacao_nao_e_desfeito(self):
        self.volta_do_laco()
        id_ = self.liberar(limite=6000, prazo="07 DIAS")["id"]
        self.volta_do_laco()
        self.volta_do_laco()
        self.erp.clientes[1] = [7500.0, 2]  # alguém subiu o limite no ERP; o prazo continua o temporário
        self.chegou_a_hora(id_)
        for _ in range(4):
            self.volta_do_laco()
        linha = self.lib(id_)
        self.assertEqual((self.erp.clientes[1], linha["situacao"], linha["voltou_limite"], linha["voltou_prazo"]),
                         ([7500.0, 7], "encerrada", False, True))

    def test_cadastro_em_uso_na_hora_da_volta(self):
        self.volta_do_laco()
        id_ = self.liberar(limite=6000)["id"]
        self.volta_do_laco()
        self.volta_do_laco()
        self.chegou_a_hora(id_)
        self.erp.em_uso = True
        self.volta_do_laco()
        self.volta_do_laco()
        self.assertEqual((self.erp.clientes[1], self.lib(id_)["situacao"]), ([6000.0, 7], "voltando"))
        self.erp.em_uso = False
        self.volta_do_laco()
        self.volta_do_laco()
        self.assertEqual((self.erp.clientes[1], self.lib(id_)["situacao"]), ([5000.0, 7], "encerrada"))


if __name__ == "__main__":
    unittest.main()
