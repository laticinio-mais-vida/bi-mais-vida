"""As gravações no ERP, do lado do coletor: a ordem assinada (bi/ordem_gravacao.py) e as duas instruções de gravação
(bi/fb_gravacao.py): o limite e o prazo de um cliente, e o setor de um funcionário.

Não precisa do Firebird: o banco é um falso no lugar de fdb.connect, com CLIENTES e OPCAOPAGAMENTO na memória e
transações que confirmam ou desfazem. O comportamento do Firebird de verdade (as travas entre duas conexões, o gatilho
do ERP) foi ensaiado numa cópia do banco: logs/ensaio_gravacao_limite_prazo.py.

O que os testes de código conferem (como TestSoSelect de tests/test_coletor.py faz com a leitura): fb_gravacao.py só
executa os seis textos fixos dele, e os únicos que não são SELECT são o UPDATE das três colunas de um cliente e o da
coluna do setor de um funcionário.
"""
from __future__ import annotations

import ast
import re
import time
import unittest
from pathlib import Path
from unittest import mock

import fdb
from fdb import ibase

from bi import fb, fb_gravacao, ordem_gravacao
from bi.fb_gravacao import (GRAVAR, GRAVAR_SETOR, LER_CLIENTE, LER_FUNCIONARIO, LER_PRAZO, LER_SETOR, GravacaoNoERP,
                             Ocupado)
from bi.ordem_gravacao import OrdemInvalida, conferir, montar, montar_setor

CHAVE = "chave-de-teste"
AGORA = 1_800_000_000


def ordem(id_=7, cliente=101, limite_antes=1500.0, prazo_antes=21, limite=1700.0, prazo=225, nome="14 E 21 DIAS",
          chave=CHAVE, em=AGORA) -> dict:
    return montar(chave, id_, cliente, limite_antes, prazo_antes, limite, prazo, nome, pedida_em=em)


class TestOrdem(unittest.TestCase):
    def test_vai_e_volta(self):
        o = ordem()
        self.assertEqual(conferir(CHAVE, o, agora=AGORA + 60),
                         {"v": 1, "tipo": "limite_prazo", "id": 7, "cliente": 101, "limite_antes": 1500.0,
                          "prazo_antes": 21, "limite": 1700.0, "prazo": 225, "prazo_nome": "14 E 21 DIAS",
                          "pedida_em": AGORA})
        self.assertEqual(len(o["assinatura"]), 64)

    def test_cliente_sem_prazo_e_corte_do_credito(self):
        o = conferir(CHAVE, montar(CHAVE, 1, 5, 0, None, 0, 3, "  A   VISTA ", pedida_em=AGORA), agora=AGORA)
        self.assertEqual((o["prazo_antes"], o["limite"], o["prazo_nome"]), (0, 0.0, "A VISTA"))

    def test_qualquer_campo_mexido_derruba_a_assinatura(self):
        for campo, valor in (("id", 8), ("cliente", 102), ("limite_antes", 1500.01), ("prazo_antes", 22),
                             ("limite", 170000.0), ("prazo", 226), ("prazo_nome", "28 DIAS"), ("pedida_em", AGORA + 1)):
            with self.subTest(campo=campo), self.assertRaises(OrdemInvalida) as c:
                conferir(CHAVE, {**ordem(), campo: valor}, agora=AGORA)
            self.assertIn("assinatura", str(c.exception))

    def test_sem_a_chave_do_site_nao_vale(self):
        with self.assertRaises(OrdemInvalida):
            conferir(CHAVE, ordem(chave="outra-chave"), agora=AGORA)
        with self.assertRaises(OrdemInvalida):
            conferir(CHAVE, {k: v for k, v in ordem().items() if k != "assinatura"}, agora=AGORA)
        with self.assertRaises(OrdemInvalida):
            conferir("", ordem(), agora=AGORA)
        with self.assertRaises(OrdemInvalida):
            montar("", 1, 1, 0, 0, 0, 1, "A VISTA")

    def test_ordem_velha_nao_vale(self):
        conferir(CHAVE, ordem(), agora=AGORA + 14 * 60)
        for depois in (16 * 60, -16 * 60):
            with self.assertRaises(OrdemInvalida) as c:
                conferir(CHAVE, ordem(), agora=AGORA + depois)
            self.assertIn("validade", str(c.exception))

    def test_formato_errado_nem_chega_na_assinatura(self):
        boa = ordem()
        for campo, valor in (("id", "7"), ("id", True), ("id", 0), ("cliente", 1.5), ("cliente", -1), ("limite", -1),
                             ("limite", float("nan")), ("limite", float("inf")), ("limite", "1700"), ("limite", True),
                             ("prazo", 0), ("prazo", None), ("prazo_antes", -1), ("prazo_nome", ""), ("prazo_nome", "  "),
                             ("prazo_nome", 3), ("prazo_nome", "X" * 101), ("tipo", "inativar"), ("v", 2),
                             ("pedida_em", "agora")):
            with self.subTest(campo=campo, valor=valor), self.assertRaises(OrdemInvalida):
                conferir(CHAVE, {**boa, campo: valor}, agora=AGORA)
        for coisa in (None, [], "UPDATE CLIENTES SET NOME = 'X'", 7):
            with self.assertRaises(OrdemInvalida):
                conferir(CHAVE, coisa, agora=AGORA)

    def test_campo_a_mais_nao_passa_adiante(self):
        o = conferir(CHAVE, {**ordem(), "sql": "DELETE FROM CLIENTES", "tabela": "VENDAS"}, agora=AGORA)
        self.assertEqual(sorted(o), ["cliente", "id", "limite", "limite_antes", "pedida_em", "prazo", "prazo_antes",
                                     "prazo_nome", "tipo", "v"])


class BancoFalso:
    """No lugar da conexão do fdb: clientes {id: [limite, número do prazo]} e prazos {id: (nome, inativo)};
    funcionarios {id: [setor, CPF, inativo]} e setores {id: nome}."""

    def __init__(self, clientes: dict, prazos: dict, funcionarios: dict | None = None, setores: dict | None = None):
        self.clientes, self.prazos = clientes, prazos
        self.funcionarios, self.setores = funcionarios or {}, setores or {}
        self.executados: list[tuple[str, tuple]] = []
        self.transacoes: list[TransacaoFalsa] = []
        self.em_uso = False            # outra transação está com a linha do cliente
        self.linhas_alcancadas = None  # o que o UPDATE diz que alcançou (None = o certo)
        self.grava_outro_valor = False
        self.default_tpb, self.main_transaction, self.fechada = None, mock.Mock(), False

    def trans(self, default_tpb=None):
        t = TransacaoFalsa(self, default_tpb)
        self.transacoes.append(t)
        return t

    def close(self):
        self.fechada = True


class TransacaoFalsa:
    def __init__(self, banco: BancoFalso, tpb):
        self.banco, self.tpb, self.pendente, self.fim = banco, tpb, {}, None

    def cursor(self):
        return CursorFalso(self)

    def commit(self):
        for chave, v in self.pendente.items():
            (self.banco.funcionarios if isinstance(chave, tuple) else self.banco.clientes).update(
                {chave[1] if isinstance(chave, tuple) else chave: v})
        self.fim = "confirmada"

    def rollback(self):
        if self.fim is None:
            self.pendente, self.fim = {}, "desfeita"


class CursorFalso:
    def __init__(self, t: TransacaoFalsa):
        self.t, self.linhas, self.rowcount = t, [], -1

    def execute(self, sql, params=()):
        b = self.t.banco
        b.executados.append((sql, tuple(params)))
        if sql is LER_CLIENTE:
            c = {**b.clientes, **self.t.pendente}.get(params[0])
            self.linhas = [] if c is None else [(c[0], c[1], b.prazos.get(c[1], (None, 0))[0])]
        elif sql is LER_PRAZO:
            self.linhas = [b.prazos[params[0]]] if params[0] in b.prazos else []
        elif sql is GRAVAR:
            if b.em_uso:
                raise fdb.DatabaseError("lock conflict on no wait transaction", -901, 335544345)
            limite, prazo, cliente = params
            self.t.pendente[cliente] = [limite + (1 if b.grava_outro_valor else 0), prazo]
            self.rowcount = 1 if b.linhas_alcancadas is None else b.linhas_alcancadas
        elif sql is LER_FUNCIONARIO:
            f = self.t.pendente.get(("f", params[0])) or b.funcionarios.get(params[0])
            self.linhas = [] if f is None else [tuple(f)]
        elif sql is LER_SETOR:
            self.linhas = [(b.setores[params[0]],)] if params[0] in b.setores else []
        elif sql is GRAVAR_SETOR:
            if b.em_uso:
                raise fdb.DatabaseError("lock conflict on no wait transaction", -901, 335544345)
            setor, funcionario = params
            atual = b.funcionarios[funcionario]
            self.t.pendente[("f", funcionario)] = [setor + (1 if b.grava_outro_valor else 0), atual[1], atual[2]]
            self.rowcount = 1 if b.linhas_alcancadas is None else b.linhas_alcancadas
        else:
            raise AssertionError(f"SQL que não é um dos seis textos fixos: {sql!r}")

    def fetchall(self):
        return list(self.linhas)


PRAZOS = {21: ("14 DIAS", 0), 225: ("14 E 21 DIAS ", 0), 27: ("90 DIAS", 1), 3: (b"A VISTA", 0)}


SETORES = {5: "MANUTENCAO", 7: b"ALMOXARIFADO", 9: "NAO USAR SETOR PADRAO", 11: "EXPEDIÇÃO "}


def ordem_setor(id_=40, funcionario=900, cpf="12345678901", antes=5, setor=7, nome="ALMOXARIFADO", chave=CHAVE,
                em=AGORA) -> dict:
    return montar_setor(chave, id_, funcionario, cpf, antes, setor, nome, pedida_em=em)


class Base(unittest.TestCase):
    def setUp(self):
        self.banco = BancoFalso({101: [1500.0, 21], 102: [None, None], 103: [800.004, 3]}, dict(PRAZOS),
                                {900: [5, "123.456.789-01", 0], 901: [7, "11122233344", 0], 902: [5, "55566677788", 1],
                                 903: [None, "99988877766", None]}, dict(SETORES))
        for troca in (mock.patch.object(fb, "_api_carregada", True),
                      mock.patch.object(fb_gravacao.fdb, "connect", return_value=self.banco)):
            self.conectar = troca.start()
            self.addCleanup(troca.stop)
        self.erp = GravacaoNoERP(r"D:\Dados\ERP.GDB", "SYSDBA", "x", host="10.0.0.5")

    def atender(self, **campos) -> dict:
        return self.erp.limite_e_prazo(conferir(CHAVE, ordem(**campos), agora=AGORA))

    def gravacoes(self) -> list[tuple]:
        return [p for sql, p in self.banco.executados if sql is GRAVAR]


class TestGravacao(Base):
    def test_grava_rele_e_confirma(self):
        r = self.atender()
        self.assertEqual(r, {"resultado": "gravado", "limite_lido": 1500.0, "prazo_lido": 21, "prazo_lido_nome": "14 DIAS"})
        self.assertEqual(self.banco.clientes[101], [1700.0, 225])
        self.assertEqual(self.gravacoes(), [(1700.0, 225, 101)])
        self.assertEqual([sql for sql, _ in self.banco.executados], [LER_CLIENTE, LER_PRAZO, GRAVAR, LER_CLIENTE])
        self.assertEqual([t.fim for t in self.banco.transacoes], ["confirmada"])
        self.assertEqual(self.banco.clientes[102], [None, None])  # os outros clientes ficam como estavam

    def test_a_transacao_e_de_escrita_sem_esperar_e_a_padrao_da_conexao_so_le(self):
        self.atender()
        tpb = self.banco.transacoes[0].tpb.render()
        self.assertIn(bytes([ibase.isc_tpb_write]), tpb)
        self.assertIn(bytes([ibase.isc_tpb_concurrency]), tpb)
        self.assertIn(bytes([ibase.isc_tpb_nowait]), tpb)
        self.assertNotIn(bytes([ibase.isc_tpb_wait]), tpb)
        self.assertEqual(self.banco.default_tpb.access_mode, ibase.isc_tpb_read)
        self.assertIs(self.banco.main_transaction.default_tpb, self.banco.default_tpb)
        self.assertEqual(self.conectar.call_args.kwargs["dsn"], r"10.0.0.5:D:\Dados\ERP.GDB")

    def test_cliente_sem_limite_e_sem_prazo(self):
        r = self.atender(cliente=102, limite_antes=0, prazo_antes=None, limite=500.0, prazo=21, nome="14 DIAS")
        self.assertEqual((r["resultado"], r["limite_lido"], r["prazo_lido"], r["prazo_lido_nome"]), ("gravado", 0.0, 0, None))
        self.assertEqual(self.banco.clientes[102], [500.0, 21])

    def test_corta_o_credito(self):
        self.assertEqual(self.atender(limite=0, prazo=3, nome="A VISTA")["resultado"], "gravado")
        self.assertEqual(self.banco.clientes[101], [0.0, 3])

    def test_cadastro_que_ja_esta_com_os_valores_novos_nao_grava(self):
        self.banco.clientes[101] = [1700.0, 225]
        r = self.atender()
        self.assertEqual((r["resultado"], r["limite_lido"], r["prazo_lido"]), ("ja_estava", 1700.0, 225))
        self.assertEqual(self.gravacoes(), [])
        self.assertEqual(self.banco.transacoes[0].fim, "desfeita")

    def test_meio_centavo_de_diferenca_conta_como_igual(self):
        self.assertEqual(self.atender(cliente=103, limite_antes=800.0, prazo_antes=3, limite=900.0, prazo=21,
                                      nome="14 DIAS")["resultado"], "gravado")

    def test_cadastro_que_mudou_depois_do_pedido_e_recusado_sem_gravar(self):
        for clientes in ([1600.0, 21], [1500.0, 3]):
            with self.subTest(clientes=clientes):
                self.banco.clientes[101] = list(clientes)
                r = self.atender()
                self.assertEqual((r["resultado"], r["codigo"]), ("recusado", "mudou"))
                self.assertEqual((r["limite_lido"], r["prazo_lido"]), tuple(clientes))
                self.assertEqual(self.banco.clientes[101], clientes)
        self.assertEqual(self.gravacoes(), [])

    def test_cliente_que_nao_existe(self):
        r = self.atender(cliente=999)
        self.assertEqual((r["resultado"], r["codigo"]), ("recusado", "sem_cliente"))
        self.assertEqual(self.gravacoes(), [])

    def test_prazo_que_nao_existe_inativo_ou_com_outro_nome(self):
        for prazo, nome in ((999, "45 DIAS"), (27, "90 DIAS"), (225, "28 DIAS")):
            with self.subTest(prazo=prazo):
                r = self.atender(prazo=prazo, nome=nome)
                self.assertEqual((r["resultado"], r["codigo"], r["limite_lido"]), ("recusado", "prazo", 1500.0))
        self.assertEqual(self.gravacoes(), [])
        self.assertEqual(self.banco.clientes[101], [1500.0, 21])

    def test_registro_em_uso_no_erp_desiste_sem_gravar(self):
        self.banco.em_uso = True
        with self.assertRaises(Ocupado):
            self.atender()
        self.assertEqual(self.banco.clientes[101], [1500.0, 21])
        self.assertEqual(self.banco.transacoes[0].fim, "desfeita")

    def test_gravacao_que_alcanca_outra_quantidade_de_linhas_e_desfeita(self):
        for linhas in (0, 2):
            self.banco.linhas_alcancadas = linhas
            with self.subTest(linhas=linhas), self.assertRaises(RuntimeError):
                self.atender()
            self.assertEqual(self.banco.clientes[101], [1500.0, 21])
            self.assertEqual(self.banco.transacoes[-1].fim, "desfeita")

    def test_releitura_que_nao_confere_e_desfeita(self):
        self.banco.grava_outro_valor = True
        with self.assertRaises(RuntimeError):
            self.atender()
        self.assertEqual(self.banco.clientes[101], [1500.0, 21])

    def test_outro_erro_do_banco_nao_vira_ocupado(self):
        erro = fdb.DatabaseError("no permission for update/write access to COLUMN CLIENTES.LIMITECREDITO", -551, 335544352)
        with mock.patch.object(CursorFalso, "execute", side_effect=erro), self.assertRaises(fdb.DatabaseError):
            self.atender()


class TestExecutar(Base):
    BANCO = {"arquivo": r"D:\Dados\ERP.GDB", "usuario": "SYSDBA", "senha": "x", "host": "10.0.0.5"}

    def executar(self, *ordens) -> list[dict]:
        return fb_gravacao.executar(self.BANCO, [conferir(CHAVE, o, agora=AGORA) for o in ordens])

    def test_uma_transacao_por_ordem_e_um_resultado_para_cada(self):
        with self.assertLogs("bi.fb_gravacao", "INFO") as logs:
            r = self.executar(ordem(), ordem(id_=8, cliente=999), ordem(id_=9, cliente=103, limite_antes=800.0,
                                                                         prazo_antes=3, limite=800.0, prazo=3,
                                                                         nome="A VISTA"))
        self.assertEqual([(x["id"], x["resultado"]) for x in r], [(7, "gravado"), (8, "recusado"), (9, "ja_estava")])
        self.assertTrue(all(len(x["em"]) == 19 for x in r))
        self.assertEqual([t.fim for t in self.banco.transacoes], ["confirmada", "desfeita", "desfeita"])
        self.assertTrue(self.banco.fechada)
        self.assertEqual(len([m for m in logs.output if "ordem" in m]), 3)  # cada gravação fica no registro

    def test_registro_em_uso_fica_para_a_proxima_tentativa(self):
        self.banco.em_uso = True
        r, = self.executar(ordem())
        self.assertEqual((r["resultado"], r["motivo"]), ("ocupado", fb_gravacao.OCUPADO))

    def test_erro_inesperado_e_falha_sem_gravar(self):
        self.banco.linhas_alcancadas = 2
        with self.assertLogs("bi.fb_gravacao", "ERROR"):
            r, = self.executar(ordem())
        self.assertEqual(r["resultado"], "falhou")
        self.assertIn("nada foi gravado", r["motivo"])
        self.assertEqual(self.banco.clientes[101], [1500.0, 21])

    def test_banco_que_nao_conecta_fica_para_a_proxima_tentativa(self):
        with mock.patch.object(fb_gravacao.fdb, "connect", side_effect=fdb.DatabaseError("connection refused", -902, 0)), \
                self.assertLogs("bi.fb_gravacao", "WARNING"):
            r = self.executar(ordem(), ordem(id_=8))
        self.assertEqual([(x["id"], x["resultado"]) for x in r], [(7, "ocupado"), (8, "ocupado")])
        self.assertIn("não conseguiu conectar", r[0]["motivo"])


class TestSetor(Base):
    def atender(self, **campos) -> dict:
        return self.erp.setor(conferir(CHAVE, ordem_setor(**campos), agora=AGORA))

    def test_grava_uma_coluna_rele_e_confirma(self):
        self.assertEqual(self.atender(), {"resultado": "gravado", "setor_lido": 5, "setor_lido_nome": "MANUTENCAO"})
        self.assertEqual(self.banco.funcionarios[900], [7, "123.456.789-01", 0])
        self.assertEqual([p for sql, p in self.banco.executados if sql is GRAVAR_SETOR], [(7, 900)])
        self.assertEqual([sql for sql, _ in self.banco.executados],
                         [LER_FUNCIONARIO, LER_SETOR, LER_SETOR, GRAVAR_SETOR, LER_FUNCIONARIO])
        self.assertEqual([t.fim for t in self.banco.transacoes], ["confirmada"])
        self.assertEqual(self.banco.transacoes[0].tpb.access_mode, ibase.isc_tpb_write)

    def test_quem_estava_sem_setor(self):
        r = self.atender(funcionario=903, cpf="99988877766", antes=0, setor=11, nome="EXPEDIÇÃO")
        self.assertEqual((r["resultado"], r["setor_lido"]), ("gravado", 0))
        self.assertEqual(self.banco.funcionarios[903][0], 11)

    def test_ja_no_setor_novo_nao_grava(self):
        r = self.atender(funcionario=901, cpf="11122233344", antes=5)
        self.assertEqual(r, {"resultado": "ja_estava", "setor_lido": 7, "setor_lido_nome": "ALMOXARIFADO"})
        self.assertNotIn(GRAVAR_SETOR, [sql for sql, _ in self.banco.executados])

    def test_recusas_sem_gravar(self):
        casos = {"sem_funcionario": {"funcionario": 999}, "outro_cpf": {"cpf": "12345678900"},
                 "inativo": {"funcionario": 902, "cpf": "55566677788"}, "mudou": {"antes": 11},
                 "setor": {"setor": 77, "nome": "LABORATORIO"}}
        for codigo, campos in casos.items():
            with self.subTest(codigo=codigo):
                self.assertEqual(self.atender(**campos)["codigo"], codigo)
        for campos in ({"setor": 7, "nome": "ALMOX"}, {"setor": 9, "nome": "NAO USAR SETOR PADRAO"}):
            with self.subTest(**campos):
                self.assertEqual(self.atender(**campos)["codigo"], "setor")
        self.assertNotIn(GRAVAR_SETOR, [sql for sql, _ in self.banco.executados])
        self.assertEqual(self.banco.funcionarios[900][0], 5)
        self.assertTrue(all(t.fim == "desfeita" for t in self.banco.transacoes))

    def test_em_uso_desiste_e_erro_desfaz(self):
        self.banco.em_uso = True
        with self.assertRaises(Ocupado):
            self.atender()
        self.banco.em_uso = False
        for campo in ("linhas_alcancadas", "grava_outro_valor"):
            setattr(self.banco, campo, 2 if campo == "linhas_alcancadas" else True)
            with self.subTest(campo=campo), self.assertRaises(RuntimeError):
                self.atender()
            setattr(self.banco, campo, None if campo == "linhas_alcancadas" else False)
        self.assertEqual(self.banco.funcionarios[900][0], 5)

    def test_executar_atende_os_dois_tipos(self):
        with mock.patch.object(fb_gravacao.fdb, "connect", return_value=self.banco):
            r = fb_gravacao.executar({"arquivo": "x", "usuario": "u", "senha": "s"},
                                     [conferir(CHAVE, ordem(), agora=AGORA), conferir(CHAVE, ordem_setor(), agora=AGORA)])
        self.assertEqual([(x["id"], x["resultado"]) for x in r], [(7, "gravado"), (40, "gravado")])
        self.assertEqual(self.banco.clientes[101][1], 225)
        self.assertEqual(self.banco.funcionarios[900][0], 7)


class TestOrdemSetor(unittest.TestCase):
    def test_vai_e_volta_e_cada_campo_assinado(self):
        self.assertEqual(conferir(CHAVE, ordem_setor(), agora=AGORA),
                         {"v": 1, "tipo": "setor_funcionario", "id": 40, "funcionario": 900, "cpf": "12345678901",
                          "setor_antes": 5, "setor": 7, "setor_nome": "ALMOXARIFADO", "pedida_em": AGORA})
        for campo, valor in (("id", 41), ("funcionario", 901), ("cpf", "12345678902"), ("setor_antes", 6),
                             ("setor", 8), ("setor_nome", "PORTARIA"), ("pedida_em", AGORA + 1)):
            with self.subTest(campo=campo), self.assertRaises(OrdemInvalida):
                conferir(CHAVE, {**ordem_setor(), campo: valor}, agora=AGORA)

    def test_formato_errado(self):
        for campos in ({"cpf": "123"}, {"cpf": 12345678901}, {"setor": 0}, {"setor_nome": "  "}, {"tipo": "outro"}):
            with self.subTest(**{k: str(v) for k, v in campos.items()}), self.assertRaises(OrdemInvalida):
                o = ordem_setor()
                conferir(CHAVE, {**o, **campos}, agora=AGORA)
        with self.assertRaises(OrdemInvalida):  # a de crédito com o tipo trocado não passa por de setor
            conferir(CHAVE, {**ordem(), "tipo": "setor_funcionario"}, agora=AGORA)


class TestOQueOCodigoGrava(unittest.TestCase):
    """Confere o arquivo que vai para a máquina do coletor, e não a intenção."""

    ARQUIVO = Path(fb_gravacao.__file__)

    def test_as_unicas_instrucoes_que_nao_sao_select(self):
        self.assertEqual(GRAVAR, "UPDATE CLIENTES SET LIMITECREDITO = ?, ID_OPCAOPAGAMENTO = ?, "
                                 "DATAULTIMAATUALIZACAO = CURRENT_TIMESTAMP WHERE ID_CLIENTE = ?")
        self.assertEqual(GRAVAR_SETOR, "UPDATE FUNCIONARIOS SET ID_SETOR = ? WHERE ID_FUNCIONARIO = ?")
        for sql in (LER_CLIENTE, LER_PRAZO, LER_FUNCIONARIO, LER_SETOR):
            fb.conferir_select(sql)  # SomenteLeitura se não for um SELECT só
        # uma linha só: a do cliente (ou do funcionário), pela chave
        self.assertRegex(GRAVAR, r"WHERE ID_CLIENTE = \?$")
        self.assertEqual(GRAVAR.count("?"), 3)
        self.assertRegex(GRAVAR_SETOR, r"WHERE ID_FUNCIONARIO = \?$")
        self.assertEqual(GRAVAR_SETOR.count("?"), 2)

    def test_so_os_seis_textos_fixos_sao_executados(self):
        arvore = ast.parse(self.ARQUIVO.read_text(encoding="utf-8"))
        nomes = ("LER_CLIENTE", "LER_PRAZO", "GRAVAR", "LER_FUNCIONARIO", "LER_SETOR", "GRAVAR_SETOR")
        fixos = {}
        for no in arvore.body:  # os seis textos estão escritos no arquivo, inteiros, sem nada montado
            if isinstance(no, ast.Assign) and getattr(no.targets[0], "id", None) in nomes:
                self.assertIsInstance(no.value, ast.Constant, no.targets[0].id)
                fixos[no.targets[0].id] = no.value.value
        self.assertEqual(fixos, {nome: getattr(fb_gravacao, nome) for nome in nomes})
        execucoes = [no for no in ast.walk(arvore) if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)
                     and no.func.attr in ("execute", "executemany", "callproc", "execute_immediate")]
        self.assertTrue(all(no.func.attr == "execute" for no in execucoes))
        # cada execução recebe um dos três textos pelo nome, e os valores só como parâmetros
        usados = [getattr(no.args[0], "id", None) for no in execucoes]
        self.assertEqual(sorted(usados), ["GRAVAR", "GRAVAR_SETOR", "LER_CLIENTE", "LER_CLIENTE", "LER_FUNCIONARIO",
                                          "LER_FUNCIONARIO", "LER_PRAZO", "LER_SETOR", "LER_SETOR"])
        for no in execucoes:
            self.assertEqual(len(no.args), 2, "o SQL e os parâmetros, nada mais")
        # nenhum outro texto do arquivo é uma instrução de gravação
        instrucao = (r"(?i)^\s*(insert\s+into|update\s+\w+\s+set|delete\s+from|drop\s+\w+|alter\s+\w+|create\s+\w+|"
                     r"grant\s+\w+|revoke\s+\w+|execute\s+(procedure|block)|set\s+generator)\b")
        self.assertRegex(GRAVAR, instrucao)  # a conferência enxerga uma gravação quando há
        self.assertRegex(GRAVAR_SETOR, instrucao)
        for no in ast.walk(arvore):
            if isinstance(no, ast.Constant) and isinstance(no.value, str) and no.value not in (GRAVAR, GRAVAR_SETOR):
                self.assertNotRegex(no.value, instrucao, no.value[:60])

    def test_a_ordem_nao_carrega_o_firebird(self):
        arvore = ast.parse(Path(ordem_gravacao.__file__).read_text(encoding="utf-8"))
        importados = {a.name.split(".")[0] for no in ast.walk(arvore) if isinstance(no, ast.Import) for a in no.names}
        importados |= {(no.module or "").split(".")[0] for no in ast.walk(arvore) if isinstance(no, ast.ImportFrom)}
        self.assertEqual(importados - {"__future__"}, {"hashlib", "hmac", "math", "time"})

    def test_o_relogio_de_verdade_vale_quando_ninguem_diz_a_hora(self):
        conferir(CHAVE, montar(CHAVE, 1, 1, 0, 0, 10, 21, "14 DIAS"))
        with self.assertRaises(OrdemInvalida):
            conferir(CHAVE, ordem(em=int(time.time()) - 3600))


if __name__ == "__main__":
    unittest.main()
