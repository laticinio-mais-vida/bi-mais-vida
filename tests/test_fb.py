"""Shim do fbclient 2.1 (bi/fb.py): o fdb 2.x pede fb_shutdown e fb_shutdown_callback, que a DLL do Firebird 2.1 não
tem, e o shim troca a classe com que o fdb abre a DLL por uma que devolve funções vazias para essas duas. No Windows o
fdb abre com ctypes.WinDLL; no Linux, com o CDLL que o fdb.ibase importou ao ser carregado, então é esse que precisa ser
trocado (trocar ctypes.CDLL não chega no fdb). O teste do Linux também roda no Windows, sem o WinDLL.

Não precisa do Firebird: abre uma biblioteca do sistema, que também não tem essas funções.

E as travas de leitura da conexão (o coletor lê o banco de produção): a transação é sempre somente leitura, a padrão da
conexão também, e consulta() recusa o que não for SELECT antes de mandar ao banco.
"""
from __future__ import annotations

import ctypes
import sys
import unittest
from unittest import mock

from fdb import ibase

from bi import fb

SISTEMA = "kernel32" if sys.platform == "win32" else None  # None: o próprio programa, no Linux


class TestShimClienteLegado(unittest.TestCase):
    def setUp(self):
        # o shim troca classes do ctypes e do fdb.ibase para o processo todo: cada teste devolve as originais no fim
        self.originais = {}
        for modulo, nome in ((ctypes, "WinDLL"), (ctypes, "CDLL"), (ibase, "CDLL")):
            if hasattr(modulo, nome):
                self.originais[modulo.__name__, nome] = getattr(modulo, nome)
                troca = mock.patch.object(modulo, nome, getattr(modulo, nome))
                troca.start()
                self.addCleanup(troca.stop)

    def conferir(self, classe, base):
        self.assertTrue(issubclass(classe, base))
        dll = classe(SISTEMA)
        for nome in ("fb_shutdown", "fb_shutdown_callback"):
            self.assertEqual(getattr(dll, nome)(), 0)
        with self.assertRaises(AttributeError):  # as outras funções que faltam continuam dando erro
            dll.funcao_que_nao_existe

    @unittest.skipUnless(hasattr(ctypes, "WinDLL"), "só no Windows")
    def test_windows_troca_o_windll(self):
        fb._instalar_shim_cliente_legado()
        self.conferir(ctypes.WinDLL, self.originais["ctypes", "WinDLL"])
        self.assertIs(ctypes.CDLL, self.originais["ctypes", "CDLL"])
        self.assertIs(ibase.CDLL, self.originais["fdb.ibase", "CDLL"])

    def test_linux_troca_o_cdll_do_fdb(self):
        if hasattr(ctypes, "WinDLL"):
            del ctypes.WinDLL  # como no Linux; o setUp devolve no fim
        fb._instalar_shim_cliente_legado()
        self.conferir(ibase.CDLL, self.originais["ctypes", "CDLL"])
        self.assertIs(ctypes.CDLL, self.originais["ctypes", "CDLL"])  # não mexe no CDLL do resto do programa


class TestSomenteLeitura(unittest.TestCase):
    def test_transacao_sempre_de_leitura(self):
        snapshot = fb.tpb_somente_leitura().render()
        lido = fb.tpb_somente_leitura("read_committed").render()
        for tpb in (snapshot, lido):
            self.assertIn(bytes([ibase.isc_tpb_read]), tpb)
            self.assertNotIn(bytes([ibase.isc_tpb_write]), tpb)
            self.assertIn(bytes([ibase.isc_tpb_nowait]), tpb)
        self.assertIn(bytes([ibase.isc_tpb_concurrency]), snapshot)
        self.assertIn(bytes([ibase.isc_tpb_read_committed, ibase.isc_tpb_rec_version]), lido)
        with self.assertRaises(ValueError) as c:
            fb.tpb_somente_leitura("serializable")
        self.assertIn("snapshot ou read_committed", str(c.exception))

    def test_so_select_passa(self):
        for sql in ("SELECT 1 FROM RDB$DATABASE", "  select\n  ID_CLIENTE FROM CLIENTES ;",
                    "SELECT FIRST 1 * FROM VENDAS", "SELECT MON$NEXT_TRANSACTION FROM MON$DATABASE",
                    "SELECT rdb$get_context('SYSTEM', 'ENGINE_VERSION') FROM RDB$DATABASE"):
            with self.subTest(sql=sql):
                fb.conferir_select(sql)
        for sql in ("DELETE FROM VENDAS", "UPDATE CLIENTES SET NOME = 'X'", "INSERT INTO VENDAS (ID_VENDA) VALUES (1)",
                    "DROP TABLE VENDAS", "GRANT ALL ON VENDAS TO PUBLIC", "EXECUTE PROCEDURE FECHA_MES", "",
                    "SELECTX FROM VENDAS", "/* x */ SELECT 1 FROM RDB$DATABASE",
                    "SELECT 1 FROM RDB$DATABASE; DELETE FROM VENDAS",
                    # SELECT que mexe no banco: o gerador avança mesmo em transação somente leitura
                    "SELECT GEN_ID(G_PEDIDOVENDAS, 1) FROM RDB$DATABASE", "SELECT gen_id (G, 1) FROM RDB$DATABASE",
                    "SELECT NEXT VALUE FOR G_PEDIDOVENDAS FROM RDB$DATABASE",
                    "SELECT * FROM PEDIDOVENDAS WHERE ID_PEDIDOVENDA = 1 WITH LOCK",
                    "SELECT * FROM PEDIDOVENDAS FOR UPDATE"):
            with self.subTest(sql=sql), self.assertRaises(fb.SomenteLeitura):
                fb.conferir_select(sql)

    def test_consulta_recusa_antes_de_chegar_ao_banco(self):
        bd = fb.BancoSomenteLeitura.__new__(fb.BancoSomenteLeitura)  # sem conectar
        bd.cur, bd.codificacao = mock.Mock(), "cp1252"
        bd.cur.fetchmany.side_effect = [[(b"JO\xc3O  ", 1), ("MARIA ", 2)], [(None, 3)], []]  # o resultado vem em partes
        with self.assertRaises(fb.SomenteLeitura):
            bd.consulta("DELETE FROM VENDAS WHERE ID_VENDA = ?", (1,))
        bd.cur.execute.assert_not_called()
        self.assertEqual(bd.consulta("SELECT NOME, ID_CLIENTE FROM CLIENTES"), [("JOÃO", 1), ("MARIA", 2), (None, 3)])
        bd.cur.execute.assert_called_once()

    def test_conexao_nao_tem_transacao_de_escrita(self):
        con = mock.MagicMock()
        with mock.patch.object(fb, "_api_carregada", True), mock.patch.object(fb.fdb, "connect", return_value=con) as conectar:
            bd = fb.BancoSomenteLeitura(r"D:\Dados\ERP.GDB", "BI_LEITURA", "x", host="10.0.0.5",
                                        isolamento="read_committed")
        self.assertEqual(conectar.call_args.kwargs["dsn"], r"10.0.0.5:D:\Dados\ERP.GDB")
        tpb = con.trans.call_args.kwargs["default_tpb"]
        self.assertEqual(tpb.access_mode, ibase.isc_tpb_read)
        # a transação que o fdb abriria sozinho (con.cursor(), con.begin()) também é somente leitura
        self.assertIs(con.default_tpb, tpb)
        self.assertIs(con.main_transaction.default_tpb, tpb)
        self.assertEqual(bd.isolamento, "read_committed")
        with mock.patch.object(fb, "_api_carregada", True), mock.patch.object(fb.fdb, "connect") as conectar, \
                self.assertRaises(ValueError):
            fb.BancoSomenteLeitura("x.gdb", "BI_LEITURA", "x", isolamento="errado")
        conectar.assert_not_called()  # isolamento errado nem abre o banco
