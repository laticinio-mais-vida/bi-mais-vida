"""Cache (bi/cache.py): a tabela de pedidos de venda é opcional, como o detalhe por cliente. Um pacote sem ela (PC com
o código anterior) continua valendo; com ela, tem de estar no formato atual. O PC extrai de novo uma vez para trazer
os pedidos, mas não fica tentando a cada minuto se a leitura deles falhou."""
from __future__ import annotations

import ast
import configparser
import datetime as dt
import inspect
import os
import re
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

import duckdb

from bi.cache import GRAVADA, NA_MEMORIA, TABELAS_ERP, Cache, _Dados
from tests.apoio import criar_calc


class TestPedidosNoCache(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def cache(self, pedidos=True, extras=False, rede=True, credito=True, parcelas=True, carteira=True,
              brindes=True, comissao=True, pedidos_detalhe=True, devolucoes_notas=True, bloqueios=True,
              cnpj=True, comissao_promotores=True, parcelas_detalhe=True, prazos=True) -> Path:
        calc = criar_calc(self.pasta, pedidos=pedidos, extras=extras, rede=rede, credito=credito, parcelas=parcelas,
                          carteira=carteira, brindes=brindes, comissao=comissao, pedidos_detalhe=pedidos_detalhe,
                          devolucoes_notas=devolucoes_notas, bloqueios=bloqueios, cnpj=cnpj,
                          comissao_promotores=comissao_promotores, parcelas_detalhe=parcelas_detalhe, prazos=prazos)
        calc.cache._con.close()
        return self.pasta / "cache.duckdb"

    def test_pedidos_detalhe_opcionais(self):
        # sem os pedidos um a um (PC com o código anterior): vale, e o PC extrai de novo uma vez para trazê-los; se a
        # leitura falhou, espera a próxima cópia
        arquivo = self.cache(pedidos_detalhe=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_pedidos_detalhe, c.sem_pedidos, c.desatualizado()), (True, False, True))
        c.info["pedidos_detalhe_erro"] = "Table unknown LISTAPEDIDOVENDA"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE pedidos_venda_itens (id_pedido INTEGER, total DOUBLE)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("pedidos_venda_itens", str(e.exception))
        arquivo.unlink()
        self.cache()
        c = Cache(ini, self.pasta)
        self.assertFalse(c.sem_pedidos_detalhe)
        c._con.close()

    def test_brindes_opcionais(self):
        # sem os brindes (PC com o código anterior): vale, e o PC extrai de novo uma vez para trazê-los; se a leitura
        # falhou, espera a próxima cópia
        arquivo = self.cache(brindes=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_brindes, c.sem_credito, c.desatualizado()), (True, False, True))
        c.info["brindes_erro"] = "Table unknown BRINDES"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE brindes_clientes_itens (data DATE, valor DOUBLE)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("brindes_clientes_itens", str(e.exception))

    def test_comissao_opcional(self):
        # sem a comissão (PC com o código anterior): vale, e o PC extrai de novo uma vez para trazê-la; se a leitura
        # falhou, espera a próxima cópia
        arquivo = self.cache(comissao=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_comissao, c.sem_brindes, c.desatualizado()), (True, False, True))
        c.info["comissao_erro"] = "Table unknown CONFIGCOMISSAOVENDEDOR"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE comissoes_percentuais (id_vendedor INTEGER, pct DOUBLE)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("comissoes_percentuais", str(e.exception))

    def test_comissao_promotores_opcional(self):
        # sem a comissão de promotor (PC com o código anterior): vale, a comissão das vendas continua, e o PC extrai de
        # novo uma vez para trazê-la; se a leitura falhou, espera a próxima cópia
        arquivo = self.cache(comissao_promotores=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_comissao_promotores, c.sem_comissao, c.desatualizado()), (True, False, True))
        c.info["comissao_promotores_erro"] = "Column unknown VALORCOMISSAOPROMOTOR"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE promotores (id INTEGER, nome VARCHAR)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("promotores", str(e.exception))
        arquivo.unlink()
        self.cache()
        c = Cache(ini, self.pasta)
        self.assertFalse(c.sem_comissao_promotores)
        c._con.close()

    def test_devolucoes_notas_opcionais(self):
        # sem as devoluções nota a nota (PC com o código anterior): vale, e o PC extrai de novo uma vez para trazê-las;
        # se a leitura falhou, espera a próxima cópia
        arquivo = self.cache(devolucoes_notas=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_devolucoes_notas, c.sem_brindes, c.desatualizado()), (True, False, True))
        c.info["devolucoes_notas_erro"] = "Column unknown NUMDOCUMENTO"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE devolucoes_notas (id_devolucao INTEGER, valor DOUBLE)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("devolucoes_notas", str(e.exception))
        arquivo.unlink()
        self.cache()
        c = Cache(ini, self.pasta)
        self.assertFalse(c.sem_devolucoes_notas)
        c._con.close()

    def test_bloqueio_opcional(self):
        # sem o bloqueio dos clientes (PC com o código anterior): vale, e o PC extrai de novo uma vez para trazê-lo; se a
        # leitura falhou, espera a próxima cópia. O site com o código anterior aceita o pacote com a tabela nova.
        arquivo = self.cache(bloqueios=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_bloqueio, c.sem_credito, c.desatualizado()), (True, False, True))
        c.info["bloqueio_erro"] = "Column unknown OBSBLOQUEADO"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE clientes_bloqueio (id INTEGER, bloqueado BOOLEAN)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("clientes_bloqueio", str(e.exception))
        arquivo.unlink()
        self.cache()
        c = Cache(ini, self.pasta)
        self.assertFalse(c.sem_bloqueio)
        c._con.close()

    def test_cnpj_opcional(self):
        # sem o CNPJ dos clientes (PC com o código anterior): vale, e o PC extrai de novo uma vez para trazê-lo; se a
        # leitura falhou, espera a próxima cópia
        arquivo = self.cache(cnpj=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_cnpj, c.sem_bloqueio, c.desatualizado()), (True, False, True))
        c.info["cnpj_erro"] = "Column unknown CGC"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE clientes_cnpj (id INTEGER)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("clientes_cnpj", str(e.exception))
        arquivo.unlink()
        self.cache()
        c = Cache(ini, self.pasta)
        self.assertFalse(c.sem_cnpj)
        c._con.close()

    def test_numeros_dos_prazos_opcionais(self):
        # sem os números dos prazos (o coletor com o código anterior): vale, e o PC extrai de novo uma vez para
        # trazê-los; se a leitura falhou, espera a próxima cópia
        arquivo = self.cache(prazos=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_prazos, c.sem_cnpj, c.sem_credito, c.desatualizado()), (True, False, False, True))
        c.info["prazos_erro"] = "Column unknown ID_OPCAOPAGAMENTO"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE prazos_erp (id INTEGER, nome VARCHAR)")  # só uma das duas, e com outras colunas
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("prazos", str(e.exception))
        arquivo.unlink()
        self.cache()
        c = Cache(ini, self.pasta)
        self.assertFalse(c.sem_prazos)
        self.assertEqual(c.consulta("SELECT id_prazo FROM clientes_prazo WHERE id = 1"), [(7,)])
        c._con.close()

    def test_parcelas_uma_a_uma_opcionais(self):
        # sem as parcelas uma a uma (PC com o código anterior): vale, o crédito funciona e o PC extrai de novo uma vez
        # para trazê-las; se a leitura falhou, espera a próxima cópia
        arquivo = self.cache(parcelas_detalhe=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_parcelas_detalhe, c.sem_credito, c.sem_parcelas, c.desatualizado()),
                         (True, False, False, True))
        c.info["parcelas_detalhe_erro"] = "Column unknown VENCIMENTOANTERIOR"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE parcelas_receber (id INTEGER, valor DOUBLE)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("parcelas_receber", str(e.exception))
        arquivo.unlink()
        self.cache()
        c = Cache(ini, self.pasta)
        self.assertFalse(c.sem_parcelas_detalhe)
        c._con.close()

    def test_carteira_opcional(self):
        # sem o histórico da carteira (PC com o código anterior): vale, e o PC extrai de novo uma vez para registrá-la;
        # se o registro falhou (banco fora do ar), espera a próxima cópia
        arquivo = self.cache(carteira=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_carteira, c.sem_rede, c.desatualizado()), (True, False, True))
        c.info["carteira_erro"] = "o banco de dados está fora do ar"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE clientes_vigencias (id_cliente INTEGER)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("clientes_vigencias", str(e.exception))

    def test_redes_opcionais(self):
        # sem a tabela das redes (frequência dos clientes): vale, e o PC extrai de novo uma vez para trazê-la
        arquivo = self.cache(rede=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_rede, c.sem_pedidos, c.desatualizado()), (True, False, True))
        c.info["rede_erro"] = "Table unknown REDES"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE clientes_rede (id INTEGER)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("clientes_rede", str(e.exception))

    def test_credito_opcional(self):
        # sem os títulos e os limites (PC com o código anterior): vale, e o PC extrai de novo uma vez para trazê-los
        arquivo = self.cache(credito=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_credito, c.sem_rede, c.desatualizado()), (True, False, True))
        c.info["credito_erro"] = "Table unknown CONTASRECEBER"
        self.assertTrue(c.desatualizado())  # as parcelas também faltam e não têm erro registrado
        c.info["parcelas_erro"] = "Table unknown CONTASRECEBER"
        self.assertTrue(c.desatualizado())  # e as parcelas uma a uma, da Inadimplência
        c.info["parcelas_detalhe_erro"] = "Table unknown CONTASRECEBER"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE titulos_receber (id INTEGER, total DOUBLE)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("titulos_receber", str(e.exception))

    def test_parcelas_opcionais(self):
        # cache do PC com o código anterior (crédito sem as parcelas): vale, o crédito funciona e o PC extrai de novo
        # uma vez para trazê-las
        arquivo = self.cache(parcelas=False)
        Cache.conferir(arquivo)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertEqual((c.sem_parcelas, c.sem_credito, c.desatualizado()), (True, False, True))
        c.info["parcelas_erro"] = "Table unknown PARCELASCONTASRECEBER"
        self.assertFalse(c.desatualizado())
        c._con.close()
        con = duckdb.connect(str(arquivo))
        con.execute("CREATE TABLE titulos_parcelas (id INTEGER)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(arquivo)
        self.assertIn("titulos_parcelas", str(e.exception))

    def test_conferir_aceita_sem_pedidos_mas_nao_errados(self):
        Cache.conferir(self.cache(pedidos=True))
        (self.pasta / "cache.duckdb").unlink()
        Cache.conferir(self.cache(pedidos=False))  # pacote do PC com o código anterior
        con = duckdb.connect(str(self.pasta / "cache.duckdb"))
        con.execute("CREATE TABLE pedidos_venda (data DATE, id_vendedor INTEGER)")
        con.close()
        with self.assertRaises(ValueError) as e:
            Cache.conferir(self.pasta / "cache.duckdb")
        self.assertIn("pedidos_venda", str(e.exception))

    def test_sem_pedidos_e_desatualizado(self):
        arquivo = self.cache(pedidos=False)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        os.utime(banco, (time.time() - 3600, time.time() - 3600))  # cópia mais velha que a extração
        ini = configparser.ConfigParser()
        ini.read_dict({"cache": {"arquivo": arquivo.name}, "banco": {"arquivo": str(banco)}})
        con = duckdb.connect(str(arquivo))
        con.execute("UPDATE info SET valor = ? WHERE chave = 'banco_mtime'", [str(time.time())])
        con.close()
        c = Cache(ini, self.pasta)
        self.assertTrue(c.sem_pedidos)
        self.assertTrue(c.desatualizado())  # falta a tabela nova: extrai de novo uma vez
        c.info["pedidos_erro"] = "Table unknown PEDIDOVENDAS"
        self.assertFalse(c.desatualizado())  # a leitura falhou: espera a próxima cópia do banco
        c._con.close()
        arquivo.unlink()
        arquivo = self.cache(pedidos=True)
        c = Cache(ini, self.pasta)
        self.assertFalse(c.sem_pedidos)
        c._con.close()


class _ErpFalso:
    """No lugar de bi.fb.BancoSomenteLeitura: responde vazio a tudo, menos aos pedidos um a um e aos itens deles, às
    devoluções nota a nota, ao bloqueio e ao CNPJ dos clientes e às parcelas uma a uma."""
    falhar_itens = False
    falhar_notas = False
    falhar_bloqueio = False
    falhar_cnpj = False
    falhar_detalhes = False
    falhar_prazos = False
    falhar_funcionarios = False
    chamadas: list = []

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def consulta(self, sql, params=()):
        type(self).chamadas.append((sql, params))
        if "FROM STATUSPEDIDO" in sql:
            return [("V", "Venda"), ("C", "Cancelado"), ("L", "Liberado")]
        if sql.startswith("SELECT p.ID_PEDIDOVENDA,"):
            # (id, data, criado em, entrega, cliente, tipo, vendedor, tipo do pedido, status, cancelada, origem,
            #  ID_VENDA, nota fiscal, total, desconto, peso líquido)
            return [
                (13, dt.date(2026, 11, 9), dt.datetime(2026, 11, 6, 8, 0), None, 7, "FUNCIONARIO", 134, "PEDIDOVENDA",
                 "A", 0, "F", None, None, 0.0, 0.0, 0.0),                                  # status fora da tabela
                (10, dt.date(2026, 11, 5), dt.datetime(2026, 11, 3, 15, 38), dt.date(2026, 11, 5), 12892, "CLIENTE",
                 134, "PEDIDOVENDA", "V", 0, "F", 749743, "055770", 176.5, 0.0, 13.84),
                (11, dt.date(2026, 11, 5), dt.datetime(2026, 11, 5, 9, 0), None, 500, "CLIENTE", 0, "PEDIDOBRINDE",
                 "B", 0, "F", 5555, "645271", 60.0, None, None),                           # brinde: ID_VENDA é BRINDES
                (12, dt.date(2026, 11, 6), dt.datetime(2026, 11, 6, 8, 0), None, 12892, "CLIENTE", 134, "PEDIDOVENDA",
                 "C", 1, "C", None, "", 90.0, 0.0, 1.0),                                   # cancelado, sem nota
            ]
        if sql.startswith("SELECT d.ID_DEVOLUCAO,"):
            if type(self).falhar_notas:
                raise RuntimeError("Column unknown NUMDOCUMENTO")
            # (id, número, série, emissão, entrada, vendedor, cliente, tipo, cancelada, produto, motivo, valor, qtd)
            return [
                (15790, "643997", "013", dt.datetime(2026, 10, 27), dt.datetime(2026, 10, 27), 120, 12270, "CLIENTE", 0,
                 32, 1, 12992.79, 300.0),
                (15741, " 001329 ", "3", dt.date(2026, 9, 25), dt.date(2026, 10, 15), 98, 500, "CLIENTE", 0, 11469, 3,
                 1239.25, 400.0),                                                          # nota do cliente, mais antiga
                (15700, "", "013", dt.date(2026, 10, 2), dt.date(2026, 10, 2), 98, 500, "CLIENTE", 1, 27, 2, 50.0, 2.0),
            ]
        if sql.startswith("SELECT ID_CLIENTE, BLOQUEADO, DATABLOQUEADO, OBSBLOQUEADO"):
            if type(self).falhar_bloqueio:
                raise RuntimeError("Column unknown OBSBLOQUEADO")
            # (cliente, bloqueado, data, observação), como o ERP guarda
            return [
                (11734, 1, dt.datetime(2026, 11, 4), "BLOQUEADO POR PERDA DE RECEBIMENTO\r\n\r\n\r\nDA NF  617569.  "),
                (9300, 1, dt.datetime(1899, 12, 30), None),                   # bloqueado sem data nem observação
                (10908, 0, dt.datetime(2024, 4, 19), "RETIRADO O PRAZO."),   # desbloqueado: a observação fica
                (5754, 0, None, "   \r\n  "),                               # só espaços: fica de fora
                (4765, None, None, b"AUTORIZA\xc7\xc3O DO FINANCEIRO"),       # texto em bytes (cp1252)
            ]
        if sql.startswith("SELECT ID_CLIENTE, CGC FROM CLIENTES"):
            if type(self).falhar_cnpj:
                raise RuntimeError("Column unknown CGC")
            return [(11734, "11.222.333/0001-81"), (9300, "123.456.789-09"),  # CPF fica de fora
                    (10908, b"22333444000155"), (5754, "   "), (4765, "00.000.000/0000-00"), (4766, "11222333000181")]
        if sql.startswith("SELECT ID_CLIENTE, ID_OPCAOPAGAMENTO FROM CLIENTES"):
            return [(11734, 21), (10908, 225), (4765, 51)]  # quem não tem prazo (vazio ou 0) nem vem do ERP
        if sql.startswith("SELECT ID_OPCAO, NOME, INATIVO FROM OPCAOPAGAMENTO"):
            if type(self).falhar_prazos:
                raise RuntimeError("Column unknown INATIVO")
            return [(21, "14 DIAS", 0), (225, " 14  E 21 DIAS ", None), (51, "7 DIAS", 0), (27, "90 DIAS", 1), (9, None, 0)]
        if sql.startswith("SELECT ID_FUNCIONARIO, CPF, ID_EMPRESA, ID_SETOR FROM FUNCIONARIOS"):
            assert "COALESCE(INATIVO, 0) = 0" in sql  # o ERP só devolve os ativos
            return [(900, "123.456.789-01", 1, 5), (901, b"11122233344", 5, None), (902, "", 1, 5),
                    (903, "1234", 0, 3)]  # sem CPF ou com CPF pela metade fica de fora
        if sql.startswith("SELECT ID_SETOR, NOME FROM SETORES"):
            if type(self).falhar_funcionarios:
                raise RuntimeError("Table unknown SETORES")
            return [(5, " MANUTENCAO "), (7, b"ALMOXARIFADO"), (9, None)]
        if sql.startswith("SELECT p.ID_PARCELA,"):
            # (parcela, título, número, vencimento, vencimento anterior, quitação, quitado, paga em parte, valor,
            #  recebido, juros, abatimento), como o ERP guarda
            return [
                (7002, 500, 2, dt.datetime(2026, 11, 21), dt.datetime(2026, 11, 21), dt.datetime(1899, 12, 30), 0, 0,
                 100.0, None, None, None),                                   # em aberto: o "zero" do ERP na quitação
                (7001, 500, 1, dt.datetime(2026, 11, 14), dt.datetime(2026, 11, 10), dt.datetime(2026, 11, 20), 1, None,
                 100.0, 100.0, 1.5, 0.0),                                    # vencimento alterado; paga com juros
                (7003, 501, None, dt.datetime(2026, 10, 1), None, None, 0, 1, 50.0, 20.0, 0, 2.5),  # paga em parte
            ]
        if sql.startswith("SELECT c.ID_CONTARECEBER, c.ID_VENDA,"):
            if type(self).falhar_detalhes:
                raise RuntimeError("Column unknown ID_VENDA")
            return [(500, 749743, " 055770 ", "14  E 21 DIAS"), (501, None, "", None), (502, 749750, "055771", "14 E 21 DIAS")]
        if "FROM LISTAPEDIDOVENDA" in sql:
            if type(self).falhar_itens:
                raise RuntimeError("Table unknown LISTAPEDIDOVENDA")
            return [(11, 32, 2.0, 30.0, 30.0, 0.0, 60.0), (10, 32, 4.04, 37.5, 38.0, 0.0, 151.5),
                    (10, 27, 1.0, 25.0, 25.0, None, 25.0)]  # fora de ordem: o cache grava por pedido
        return []


class TestPedidosUmAUm(unittest.TestCase):
    """A extração dos pedidos um a um (Cache._extrair), sem o Firebird."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        self.ini = configparser.ConfigParser()
        self.ini.read_dict({"cache": {"arquivo": "cache.duckdb", "inicio": "2024-01-01"},
                            "banco": {"arquivo": str(banco), "usuario": "SYSDBA", "senha": "x"}})
        _ErpFalso.falhar_itens, _ErpFalso.falhar_notas, _ErpFalso.falhar_bloqueio = False, False, False
        _ErpFalso.falhar_cnpj = False
        _ErpFalso.falhar_detalhes = False
        _ErpFalso.falhar_prazos = False
        _ErpFalso.falhar_funcionarios = False
        _ErpFalso.chamadas = []

    def tearDown(self):
        self._tmp.cleanup()

    def atualizar(self) -> Cache:
        c = Cache(self.ini, self.pasta)
        with mock.patch("bi.fb.BancoSomenteLeitura", _ErpFalso):
            c.atualizar()
        self.assertIsNone(c.estado["erro"])
        return c

    def test_pedidos_e_itens_no_cache(self):
        c = self.atualizar()
        self.assertFalse(c.sem_pedidos_detalhe)
        pedidos = {r[0]: r for r in c.consulta(
            "SELECT id, data, entrega, tipopedido, status, status_nome, cancelada, id_venda, id_brinde, nota_fiscal, "
            "total, desconto, peso_liquido FROM pedidos_venda_detalhe")}
        self.assertEqual(pedidos[10], (10, dt.date(2026, 11, 5), dt.date(2026, 11, 5), "PEDIDOVENDA", "V", "Venda",
                                       False, 749743, None, "055770", 176.5, 0.0, 13.84))
        # pedido de brinde: o código do ERP vai para id_brinde (a nota é a do brinde), e o status B ganha nome mesmo
        # fora da STATUSPEDIDO; a nota fica em texto, com o zero da frente
        self.assertEqual(pedidos[11][3:13], ("PEDIDOBRINDE", "B", "Brinde", False, None, 5555, "645271", 60.0, 0.0, 0.0))
        self.assertEqual(pedidos[12][4:10], ("C", "Cancelado", True, None, None, None))  # sem nota: vazio vira nulo
        self.assertEqual(pedidos[13][4:6], ("A", None))
        itens = c.consulta("SELECT id_pedido, COUNT(*), SUM(total) FROM pedidos_venda_itens GROUP BY 1 ORDER BY 1")
        self.assertEqual(itens, [(10, 2, 176.5), (11, 1, 60.0)])
        # gravados em ordem (sem índice, a consulta de um pedido ou período pula o resto)
        self.assertEqual([r[0] for r in c.consulta("SELECT id_pedido FROM pedidos_venda_itens")], [10, 10, 11])
        self.assertEqual([r[0] for r in c.consulta("SELECT id FROM pedidos_venda_detalhe")], [10, 11, 12, 13])
        # pedido para entregar nos próximos dias entra; mais longe, não
        params = next(p for s, p in _ErpFalso.chamadas if s.startswith("SELECT p.ID_PEDIDOVENDA,"))
        self.assertEqual(params[1].date(), dt.date.today() + dt.timedelta(days=31))
        self.assertNotIn("pedidos_detalhe_erro", c.info)
        c._con.close()

    def test_falha_nos_itens_deixa_os_dois_de_fora(self):
        _ErpFalso.falhar_itens = True
        c = self.atualizar()
        self.assertTrue(c.sem_pedidos_detalhe)
        self.assertIn("LISTAPEDIDOVENDA", c.info["pedidos_detalhe_erro"])
        nomes = {r[0] for r in c.consulta("SELECT table_name FROM information_schema.tables")}
        self.assertFalse(nomes & {"pedidos_venda_detalhe", "pedidos_venda_itens"})
        self.assertIn("pedidos_venda", nomes)  # o resto da extração segue
        self.assertFalse(c.desatualizado())  # espera a próxima cópia
        c._con.close()


    def test_devolucoes_nota_a_nota(self):
        c = self.atualizar()
        self.assertFalse(c.sem_devolucoes_notas)
        notas = {r[0]: r for r in c.consulta(
            "SELECT id_devolucao, nota, serie, emissao, data, id_vendedor, id_cliente, tipocliente, cancelada, id_produto, "
            "id_motivo, valor, quantidade FROM devolucoes_notas")}
        # o número fica em texto, com o zero da frente e sem espaços; a emissão pode ser bem antes da entrada
        self.assertEqual(notas[15741][1:5], ("001329", "3", dt.date(2026, 9, 25), dt.date(2026, 10, 15)))
        self.assertEqual(notas[15790][1:3] + notas[15790][4:5], ("643997", "013", dt.date(2026, 10, 27)))
        self.assertEqual(notas[15700][1], None)  # sem número: vazio vira nulo
        self.assertEqual(notas[15700][8], True)  # cancelada, com a marca
        # gravadas por entrada (sem índice, como os pedidos)
        self.assertEqual([r[0] for r in c.consulta("SELECT id_devolucao FROM devolucoes_notas")], [15700, 15741, 15790])
        self.assertNotIn("devolucoes_notas_erro", c.info)
        c._con.close()

    def test_falha_nas_notas_de_devolucao(self):
        _ErpFalso.falhar_notas = True
        c = self.atualizar()
        self.assertTrue(c.sem_devolucoes_notas)
        self.assertIn("NUMDOCUMENTO", c.info["devolucoes_notas_erro"])
        nomes = {r[0] for r in c.consulta("SELECT table_name FROM information_schema.tables")}
        self.assertNotIn("devolucoes_notas", nomes)
        self.assertIn("devolucoes_clientes_itens", nomes)  # o resto da extração segue
        self.assertFalse(c.desatualizado())  # espera a próxima cópia
        c._con.close()

    def test_bloqueio_dos_clientes(self):
        c = self.atualizar()
        self.assertFalse(c.sem_bloqueio)
        linhas = {r[0]: r[1:] for r in c.consulta("SELECT id, bloqueado, data, observacao FROM clientes_bloqueio")}
        self.assertEqual(linhas, {
            11734: (True, dt.date(2026, 11, 4), "BLOQUEADO POR PERDA DE RECEBIMENTO\n\nDA NF 617569."),
            9300: (True, None, None),  # o "zero" do ERP (30/12/1899) vira nulo
            10908: (False, dt.date(2024, 4, 19), "RETIRADO O PRAZO."),
            4765: (False, None, "AUTORIZAÇÃO DO FINANCEIRO"),
        })  # o 5754 (só espaços, sem bloqueio) fica de fora
        self.assertNotIn("bloqueio_erro", c.info)
        c._con.close()

    def test_cnpj_dos_clientes(self):
        c = self.atualizar()
        self.assertFalse(c.sem_cnpj)
        # só os 14 dígitos; CPF, vazio e zeros ficam de fora; dois códigos podem ter o mesmo CNPJ
        self.assertEqual(sorted(c.consulta("SELECT id, cnpj FROM clientes_cnpj")),
                         [(4766, "11222333000181"), (10908, "22333444000155"), (11734, "11222333000181")])
        self.assertNotIn("cnpj_erro", c.info)
        c._con.close()

    def test_numeros_dos_prazos(self):
        c = self.atualizar()
        self.assertFalse(c.sem_prazos)
        self.assertEqual(sorted(c.consulta("SELECT id, id_prazo FROM clientes_prazo")), [(4765, 51), (10908, 225), (11734, 21)])
        # todos os prazos do ERP, com o nome sem espaços a mais e a marca de inativo (vazia = ativo)
        self.assertEqual(sorted(c.consulta("SELECT id, nome, inativo FROM prazos_erp")),
                         [(9, "", 0), (21, "14 DIAS", 0), (27, "90 DIAS", 1), (51, "7 DIAS", 0), (225, "14 E 21 DIAS", 0)])
        self.assertNotIn("prazos_erro", c.info)
        c._con.close()

    def test_falha_nos_prazos_deixa_as_duas_tabelas_de_fora(self):
        _ErpFalso.falhar_prazos = True
        c = self.atualizar()
        self.assertTrue(c.sem_prazos)
        self.assertIn("INATIVO", c.info["prazos_erro"])
        tabelas = {r[0] for r in c.consulta("SELECT table_name FROM information_schema.tables")}
        self.assertFalse({"clientes_prazo", "prazos_erp"} & tabelas)
        self.assertIn("clientes_cnpj", tabelas)
        self.assertFalse(c.desatualizado())  # espera a próxima cópia
        c._con.close()

    def test_funcionarios_e_setores(self):
        c = self.atualizar()
        self.assertFalse(c.sem_funcionarios)
        self.assertEqual(sorted(c.consulta("SELECT * FROM funcionarios_erp")),
                         [(900, "12345678901", 1, 5), (901, "11122233344", 5, 0)])
        self.assertEqual(sorted(c.consulta("SELECT * FROM setores_erp")), [(5, "MANUTENCAO"), (7, "ALMOXARIFADO"), (9, "")])
        self.assertNotIn("funcionarios_erro", c.info)
        c._con.close()

    def test_falha_nos_funcionarios_deixa_as_duas_tabelas_de_fora(self):
        _ErpFalso.falhar_funcionarios = True
        c = self.atualizar()
        self.assertTrue(c.sem_funcionarios)
        self.assertIn("SETORES", c.info["funcionarios_erro"])
        tabelas = {r[0] for r in c.consulta("SELECT table_name FROM information_schema.tables")}
        self.assertFalse({"funcionarios_erp", "setores_erp"} & tabelas)
        self.assertIn("prazos_erp", tabelas)
        self.assertFalse(c.desatualizado())  # espera a próxima cópia
        c._con.close()

    def test_falha_no_cnpj(self):
        _ErpFalso.falhar_cnpj = True
        c = self.atualizar()
        self.assertTrue(c.sem_cnpj)
        self.assertIn("CGC", c.info["cnpj_erro"])
        self.assertIn("clientes_bloqueio", {r[0] for r in c.consulta("SELECT table_name FROM information_schema.tables")})
        self.assertFalse(c.desatualizado())  # espera a próxima cópia
        c._con.close()

    def test_parcelas_uma_a_uma(self):
        c = self.atualizar()
        self.assertFalse(c.sem_parcelas_detalhe)
        # gravadas por vencimento (sem índice, como os pedidos); número e valores vazios viram zero
        self.assertEqual(c.consulta("SELECT * FROM parcelas_receber"), [
            (7003, 501, 0, dt.date(2026, 10, 1), None, None, 0, 1, 50.0, 20.0, 0.0, 2.5),
            (7001, 500, 1, dt.date(2026, 11, 14), dt.date(2026, 11, 10), dt.date(2026, 11, 20), 1, 0, 100.0, 100.0, 1.5, 0.0),
            (7002, 500, 2, dt.date(2026, 11, 21), dt.date(2026, 11, 21), None, 0, 0, 100.0, 0.0, 0.0, 0.0),
        ])
        # a nota em texto, com o zero da frente e sem espaços; o prazo sem os espaços repetidos; vazios viram nulo
        self.assertEqual(c.consulta("SELECT * FROM titulos_detalhes"), [
            (500, 749743, "055770", "14 E 21 DIAS"), (501, None, None, None), (502, 749750, "055771", "14 E 21 DIAS")])
        self.assertNotIn("parcelas_detalhe_erro", c.info)
        c._con.close()

    def test_falha_nas_parcelas_uma_a_uma(self):
        # as duas tabelas vêm juntas ou nenhuma: a falha na segunda leitura deixa as parcelas de fora também
        _ErpFalso.falhar_detalhes = True
        c = self.atualizar()
        self.assertTrue(c.sem_parcelas_detalhe)
        self.assertIn("ID_VENDA", c.info["parcelas_detalhe_erro"])
        nomes = {r[0] for r in c.consulta("SELECT table_name FROM information_schema.tables")}
        self.assertFalse(nomes & {"parcelas_receber", "titulos_detalhes"})
        self.assertTrue({"titulos_receber", "titulos_parcelas"} <= nomes)  # o crédito segue
        self.assertFalse(c.desatualizado())  # espera a próxima cópia
        c._con.close()

    def test_falha_no_bloqueio(self):
        _ErpFalso.falhar_bloqueio = True
        c = self.atualizar()
        self.assertTrue(c.sem_bloqueio)
        self.assertIn("OBSBLOQUEADO", c.info["bloqueio_erro"])
        nomes = {r[0] for r in c.consulta("SELECT table_name FROM information_schema.tables")}
        self.assertNotIn("clientes_bloqueio", nomes)
        self.assertIn("clientes_detalhes", nomes)  # o resto da extração segue
        self.assertFalse(c.desatualizado())  # espera a próxima cópia
        c._con.close()


class TestGravaConformeLe(unittest.TestCase):
    """Cada tabela vai para o cache novo assim que é lida, e não todas juntas no fim (a extração inteira na memória
    passava de 1,8 GB). O resultado é o mesmo; o que muda é o que acontece quando algo falha no meio."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        banco = self.pasta / "copia.gdb"
        banco.write_bytes(b"x")
        self.ini = configparser.ConfigParser()
        self.ini.read_dict({"cache": {"arquivo": "cache.duckdb", "inicio": "2024-01-01"},
                            "banco": {"arquivo": str(banco), "usuario": "SYSDBA", "senha": "x"}})
        _ErpFalso.falhar_itens = _ErpFalso.falhar_notas = _ErpFalso.falhar_bloqueio = False
        _ErpFalso.falhar_cnpj = _ErpFalso.falhar_detalhes = _ErpFalso.falhar_prazos = False

    def tearDown(self):
        self._tmp.cleanup()

    def test_so_o_que_o_resto_da_extracao_usa_fica_na_memoria(self):
        gravadas = []
        d = _Dados(lambda nome, linhas: gravadas.append((nome, linhas)))
        d["vendas_itens"] = [(dt.date(2026, 11, 5), 1, 2, 3.0, 4.0)]  # o último dia com venda sai daqui
        d["clientes"], d["produtos"] = [(1, "A", 2)], [(9, "QUEIJO", 1, "FRIOS", "KG", 0)]
        d.update(motivos=[(1, "VENCIDO")], info=[("data_ref", "2026-11-05")])  # o update também passa pela gravação
        self.assertEqual(gravadas, [("produtos", [(9, "QUEIJO", 1, "FRIOS", "KG", 0)]), ("motivos", [(1, "VENCIDO")])])
        self.assertIs(d["produtos"], GRAVADA)
        self.assertIs(d["motivos"], GRAVADA)
        self.assertEqual((d["clientes"], d["info"]), ([(1, "A", 2)], [("data_ref", "2026-11-05")]))
        self.assertEqual(len(d["vendas_itens"]), 1)
        self.assertEqual(NA_MEMORIA, {"info", "vendas_itens", "clientes", "clientes_detalhes"})

    def test_falha_de_gravacao_para_a_extracao_inteira(self):
        # numa tabela de um grupo opcional: a leitura do ERP que falha deixa o cache sem ela, mas a gravação que falha
        # não pode deixar um cache com a tabela pela metade
        boa = Cache._gravar

        def gravar(con, nome, linhas):
            if nome == "pedidos_venda_itens":
                raise duckdb.ConversionException("Could not convert string 'x' to INT32")
            boa(con, nome, linhas)
        c = Cache(self.ini, self.pasta)
        with mock.patch("bi.fb.BancoSomenteLeitura", _ErpFalso), mock.patch.object(Cache, "_gravar", staticmethod(gravar)), \
                self.assertLogs("bi.cache", "ERROR"):
            c.atualizar()
        self.assertIn("não deu para gravar pedidos_venda_itens", c.estado["erro"])
        self.assertFalse(c.pronto())
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir()), ["copia.gdb"])  # nem o cache novo pela metade

    def test_restos_de_uma_extracao_interrompida_sao_limpos(self):
        # o processo foi encerrado à força no meio (docker stop, tempo máximo): sobram o cache novo pela metade e o
        # registro de gravação dele, que não podem atrapalhar nem entrar na extração seguinte
        (self.pasta / "cache.novo.duckdb").write_bytes(b"pela metade")
        (self.pasta / "cache.novo.duckdb.wal").write_bytes(b"lixo de outra extracao")
        c = Cache(self.ini, self.pasta)
        with mock.patch("bi.fb.BancoSomenteLeitura", _ErpFalso):
            c.atualizar()
        self.assertIsNone(c.estado["erro"])
        self.assertTrue(c.pronto())
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir()), ["cache.duckdb", "copia.gdb"])
        c._con.close()

    def test_erp_fora_do_ar_nao_deixa_arquivo(self):
        class ForaDoAr(_ErpFalso):
            def __init__(self, *a, **k):
                raise RuntimeError("Unable to complete network request to host")
        c = Cache(self.ini, self.pasta)
        with mock.patch("bi.fb.BancoSomenteLeitura", ForaDoAr), self.assertLogs("bi.cache", "ERROR"):
            c.atualizar()
        self.assertIn("Unable to complete", c.estado["erro"])
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir()), ["copia.gdb"])
        # e, com um cache bom em uso, ele continua valendo depois da falha
        with mock.patch("bi.fb.BancoSomenteLeitura", _ErpFalso):
            c.atualizar()
        self.assertTrue(c.pronto())
        with mock.patch("bi.fb.BancoSomenteLeitura", ForaDoAr), self.assertLogs("bi.cache", "ERROR"):
            c.atualizar()
        self.assertTrue(c.pronto())
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir()), ["cache.duckdb", "copia.gdb"])
        c._con.close()


class TestTabelasDoErp(unittest.TestCase):
    """TABELAS_ERP é a lista das tabelas que a extração lê: o coletor dá GRANT SELECT só nelas e confere uma a uma."""

    def test_acompanha_o_sql_da_extracao(self):
        # os textos do método (o Python já junta os pedaços de cada SQL) e, neles, o nome depois de FROM e de JOIN;
        # o "FROM v.DATA" do EXTRACT não é tabela
        arvore = ast.parse(textwrap.dedent(inspect.getsource(Cache._extrair)))
        textos = [n.value for n in ast.walk(arvore) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
        lidas = {t for texto in textos if texto.lstrip().upper().startswith("SELECT")
                 for t in re.findall(r"\b(?:FROM|JOIN)\s+([A-Z][A-Z0-9_$]+)\b(?!\.)", texto)}
        self.assertEqual(lidas, set(TABELAS_ERP))
        self.assertEqual(list(TABELAS_ERP), sorted(set(TABELAS_ERP)))  # sem repetir, em ordem


class TestLeituraAoVivo(unittest.TestCase):
    """O coletor lê o banco em uso, de outra máquina: não há arquivo para olhar a data."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        self.ini = configparser.ConfigParser()
        self.ini.read_dict({"cache": {"arquivo": "cache.duckdb", "inicio": "2024-01-01"},
                            "banco": {"arquivo": r"D:\Dados\NAO-EXISTE-AQUI.GDB", "usuario": "BI_LEITURA", "senha": "x",
                                      "host": "10.0.0.5", "isolamento": "read_committed"}})
        _ErpFalso.falhar_itens = _ErpFalso.falhar_notas = _ErpFalso.falhar_bloqueio = False
        _ErpFalso.falhar_cnpj = _ErpFalso.falhar_detalhes = _ErpFalso.falhar_prazos = False

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_data_dos_dados_e_a_hora_da_leitura(self):
        c = Cache(self.ini, self.pasta)
        c.ao_vivo = True
        antes = dt.datetime.now().replace(second=0, microsecond=0)
        with mock.patch("bi.fb.BancoSomenteLeitura", _ErpFalso):
            c.atualizar()
        self.assertIsNone(c.estado["erro"])
        self.assertGreaterEqual(dt.datetime.fromisoformat(c.info["banco_copia"]), antes)
        self.assertEqual(c.info["origem"], "coletor")
        self.assertEqual(c.dia_da_copia(), dt.date.today())
        c._con.close()

    def test_copia_no_pc_continua_pela_data_do_arquivo(self):
        c = Cache(self.ini, self.pasta)  # sem ao_vivo, e o arquivo não existe: a extração falha como antes
        with mock.patch("bi.fb.BancoSomenteLeitura", _ErpFalso), self.assertLogs("bi.cache", "ERROR"):
            c.atualizar()
        self.assertIsNotNone(c.estado["erro"])


if __name__ == "__main__":
    unittest.main()
