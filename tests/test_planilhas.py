"""Planilha de metas opcional (bi/planilhas.py PlanilhaMonitorada): as metas vêm das aprovadas no painel, então sem o
arquivo o painel abre com a planilha vazia, sem aviso. Se o arquivo existia e sumiu, a última leitura continua, com
aviso; se ele aparece depois, passa a ser lido.

Não precisa de banco: o leitor é uma função de teste que conta as leituras.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from bi.planilhas import PlanilhaMonitorada


class TestPlanilhaOpcional(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.arquivo = Path(self.pasta.name) / "METAS.xlsx"
        self.leituras = 0

    def tearDown(self):
        self.pasta.cleanup()

    def ler(self, arquivo):
        self.leituras += 1
        return [{"linha": arquivo.read_text()}]

    def gravar(self, texto: str, mtime: int):
        self.arquivo.write_text(texto)
        os.utime(self.arquivo, (mtime, mtime))  # a assinatura é (mtime, tamanho): datas diferentes a cada gravação

    def test_sem_arquivo_e_planilha_vazia_sem_aviso(self):
        p = PlanilhaMonitorada(self.arquivo, self.ler)
        self.assertEqual(p.dados(), [])
        self.assertIsNone(p.aviso)
        self.assertEqual(p.versao, 1)
        self.assertEqual(p.dados(), [])  # de novo: nada muda, a versão não sobe
        self.assertEqual(p.versao, 1)
        self.assertEqual(self.leituras, 0)

    def test_arquivo_que_aparece_depois_passa_a_ser_lido(self):
        p = PlanilhaMonitorada(self.arquivo, self.ler)
        self.assertEqual(p.dados(), [])
        self.gravar("a", 1_000_000)
        self.assertEqual(p.dados(), [{"linha": "a"}])
        self.assertIsNone(p.aviso)
        self.assertEqual(p.versao, 2)

    def test_arquivo_que_some_mantem_a_ultima_leitura_com_aviso(self):
        self.gravar("a", 1_000_000)
        p = PlanilhaMonitorada(self.arquivo, self.ler)
        self.assertEqual(p.dados(), [{"linha": "a"}])
        self.arquivo.unlink()
        self.assertEqual(p.dados(), [{"linha": "a"}])
        self.assertIn("não foi encontrada", p.aviso)
        self.gravar("b", 2_000_000)  # voltou, com outro conteúdo
        self.assertEqual(p.dados(), [{"linha": "b"}])
        self.assertIsNone(p.aviso)

    def test_arquivo_ilegivel_na_primeira_leitura_ainda_e_erro(self):
        self.gravar("a", 1_000_000)

        def quebra(_):
            raise ValueError("nenhuma aba tem as colunas")

        with self.assertRaisesRegex(RuntimeError, "não foi possível ler"):
            PlanilhaMonitorada(self.arquivo, quebra).dados()


if __name__ == "__main__":
    unittest.main()
