"""A tabela formulas do Assistente (bi/formulas.py): o texto de abertura de cada módulo repartido em tópicos, o corte
pelas páginas e pelas abas de quem pergunta, e a leitura pelo consultar_sql (TabelasExtras em bi/assistente.py).

Rodar na raiz do projeto: python -m unittest discover -s tests
"""
from __future__ import annotations

import unittest

from bi.acesso import PAGINAS
from bi.assistente import ESQUEMA, INSTRUCOES, Ferramentas, TabelasExtras
from bi.formulas import (ABAS_PREMIACOES, COLUNAS, GERAL, MAX_BLOCO, NOTAS_TECNICAS, SUPERVISORES, TEXTOS, TITULO,
                         Formulas, aba_do_rotulo, blocos, texto_do_modulo)
from bi.premiacoes import ABAS, SUPERVISORES as SUPERVISORES_DA_PAGINA, TITULOS_ABAS
from tests.apoio import (USUARIO_ADMIN, ClienteFalso, ConversasFalsas, bloco_ferramenta, bloco_texto,
                         criar_assistente, resposta)
from tests.test_arquivos import TEM_XLSX, ler_excel
from tests.test_assistente import Base


class TestBlocos(unittest.TestCase):
    def test_reparte_pelos_paragrafos_e_pelo_rotulo(self):
        titulo, lista = blocos("""Página X: o que ela mostra.

            Quem entra: os clientes ativos
            - e só eles.

            1. Aderência (20 pontos): semanas com compra ÷ semanas.

            Um parágrafo sem rótulo, que os textos do painel não podem ter.

            Notas técnicas: fica na tabela regras.""".replace("\n            ", "\n"))
        self.assertEqual(titulo, "Página X: o que ela mostra.")
        self.assertEqual([r for r, _ in lista], ["Quem entra", "1. Aderência (20 pontos)", None, "Notas técnicas"])
        self.assertEqual(lista[0][1], "os clientes ativos\n- e só eles.")
        self.assertEqual(blocos(""), ("", []))

    def test_aba_das_premiacoes_pelo_rotulo(self):
        self.assertEqual(aba_do_rotulo("Supervisores — trava e bônus"), (True, "supervisores"))
        self.assertEqual(aba_do_rotulo("Comissão - promotores"), (True, "comissao"))
        self.assertEqual(aba_do_rotulo("Geral — quem fica oculto"), (True, None))
        self.assertEqual(aba_do_rotulo("Faixas"), (False, None))
        # as abas daqui são as da página
        self.assertEqual({a for a in ABAS_PREMIACOES.values() if a}, set(ABAS))
        self.assertEqual({t.lower() for t in TITULOS_ABAS.values()}, {k for k, a in ABAS_PREMIACOES.items() if a})
        self.assertEqual(SUPERVISORES, SUPERVISORES_DA_PAGINA)


class TestTextos(unittest.TestCase):
    """Os textos de abertura dos módulos no formato que a tabela precisa (quem muda um texto e esquece o rótulo, ou
    escreve um bloco que não cabe numa consulta, vê aqui)."""

    def test_paginas_e_assuntos(self):
        for modulo, paginas, pagina, assunto in TEXTOS:
            self.assertTrue(set(paginas or ()) <= set(PAGINAS), modulo)
            self.assertIn(pagina, [GERAL, *PAGINAS.values()], modulo)
        assuntos = [t[3] for t in TEXTOS]
        self.assertEqual(len(assuntos), len(set(assuntos)))

    def test_todo_bloco_tem_rotulo_e_cabe_numa_consulta(self):
        for modulo, *_ in TEXTOS:
            titulo, lista = blocos(texto_do_modulo(modulo))
            self.assertTrue(titulo, f"bi/{modulo}.py sem texto de abertura")
            self.assertTrue(lista, f"bi/{modulo}.py: o texto de abertura só tem o título")
            sem_rotulo = [t[:60] for r, t in lista if r is None]
            self.assertFalse(sem_rotulo, f"bi/{modulo}.py: bloco sem 'rótulo:' no começo: {sem_rotulo}")
            rotulos = [TITULO, *(r for r, _ in lista)]  # o título vira o tópico TITULO: nenhum bloco usa esse rótulo
            self.assertEqual(len(rotulos), len(set(rotulos)), f"bi/{modulo}.py: rótulo repetido")
            for rotulo, texto in [(TITULO, titulo), *lista]:
                self.assertLessEqual(len(texto), MAX_BLOCO, f"bi/{modulo}.py: o bloco {rotulo!r} passou do tamanho")

    def test_blocos_das_premiacoes_dizem_a_aba(self):
        _, lista = blocos(texto_do_modulo("premiacoes"))
        for rotulo, _ in lista:
            if not rotulo.lower().startswith(NOTAS_TECNICAS):
                self.assertTrue(aba_do_rotulo(rotulo)[0], f"bi/premiacoes.py: o rótulo {rotulo!r} não diz a aba")

    def test_o_que_e_tecnico_nao_vai_para_o_assistente(self):
        tudo = Formulas().itens()
        self.assertFalse([i for i in tudo if i["topico"].lower().startswith(NOTAS_TECNICAS)])
        acesso = "\n".join(i["texto"] for i in tudo if i["modulo"] in ("acesso", "google_agenda"))
        for palavra in ("PBKDF2", "HMAC", "PKCE", "refresh token", "config.ini"):
            self.assertNotIn(palavra.lower(), acesso.lower())


class TestCorte(unittest.TestCase):
    def setUp(self):
        self.f = Formulas()

    def paginas_de(self, linhas) -> set[str]:
        return {ln[0] for ln in linhas}

    def test_so_as_paginas_do_acesso(self):
        so_metas = self.f.linhas(["metas", "assistente"])
        self.assertEqual(self.paginas_de(so_metas), {GERAL, PAGINAS["metas"]})
        self.assertNotIn("Histórico da carteira", {ln[1] for ln in so_metas})  # só com Gestão, Sugestão, Manejo ou CRM
        self.assertIn("Histórico da carteira", {ln[1] for ln in self.f.linhas(["manejo"])})
        self.assertEqual(self.paginas_de(self.f.linhas([])), {GERAL})
        todas = self.f.linhas(list(PAGINAS))
        self.assertEqual({ln[1] for ln in todas}, {t[3] for t in TEXTOS})
        self.assertEqual(self.paginas_de(todas), {GERAL, *(PAGINAS[p] for p in PAGINAS if p != "assistente")})
        # as linhas no formato das colunas, com o título de cada texto no tópico TITULO
        self.assertTrue(all(len(ln) == len(COLUNAS.split(", ")) for ln in todas))
        self.assertEqual(sum(ln[3] == TITULO for ln in todas), len(TEXTOS))

    def test_premiacoes_so_as_abas_da_pessoa(self):
        def topicos(abas):
            return {ln[3] for ln in self.f.linhas(["premiacoes"], abas) if ln[1] == "Premiações"}
        todas, so_vendedores, nenhuma = topicos(None), topicos(["vendedores"]), topicos([])
        self.assertTrue(any(t.startswith("Supervisores") for t in todas))
        self.assertTrue(any(t.startswith("Comissão") for t in todas))
        self.assertTrue(any(t.startswith("Vendedores") for t in so_vendedores))
        self.assertFalse([t for t in so_vendedores if t.startswith(("Supervisores", "Comissão"))])
        self.assertFalse([t for t in nenhuma if t.startswith(("Vendedores", "Supervisores", "Comissão"))])
        self.assertIn(TITULO, nenhuma)

    def test_premiacoes_o_valor_de_um_supervisor_so_para_quem_ve_o_quadro_dele(self):
        def textos(supervisores):
            return " ".join(ln[4] for ln in self.f.linhas(["premiacoes"], ["supervisores"], supervisores)
                            if ln[3].startswith("Supervisores"))
        todos, so_marcos, nenhum = textos(None), textos(["marcos"]), textos([])
        self.assertIn("Valdirene", todos)
        self.assertIn("Marcos", todos)
        self.assertNotIn("Valdirene", so_marcos)  # o bloco que cita os três fica de fora: ele não vê os outros quadros
        self.assertNotIn("Valdirene", nenhum)
        self.assertIn("alcance = realizado ÷ meta", so_marcos)  # as regras que valem para todos continuam
        # nos blocos das outras abas e nos gerais não há valor de supervisor
        outros = " ".join(i["texto"] for i in self.f.itens() if i["modulo"] == "premiacoes" and i["aba"] != "supervisores")
        for valor in ("6.000", "9.000", "R$ 450"):
            self.assertNotIn(valor, outros)


class TestNoAssistente(Base):
    """A IA lê a tabela com o consultar_sql de sempre: ela é criada no cursor da pergunta, só quando a consulta a cita."""

    LINHAS = [("Metas", "Metas", 0, TITULO, "As metas."), ("Metas", "Metas", 1, "Ritmo esperado", "Dias passados ÷ dias."),
              ("Geral", "Dias úteis", 0, TITULO, "Os dias úteis.")]

    def extras(self, chamadas=None, negadas=None):
        def linhas():
            if chamadas is not None:
                chamadas.append(1)
            return list(self.LINHAS)
        return TabelasExtras({"formulas": (COLUNAS, linhas)}, negadas)

    def test_consulta_cria_a_tabela_so_quando_cita(self):
        chamadas = []
        a = criar_assistente(self.pasta, self.calc)
        f = Ferramentas(a.recorte(None), self.calc, a.cfg, None, extras=self.extras(chamadas))
        r, p = f.executar("consultar_sql", {"sql": "SELECT COUNT(*) FROM clientes", "objetivo": "t"})
        self.assertIsNone(p["erro"])
        self.assertEqual(chamadas, [])  # pergunta de vendas não paga pela tabela
        r, p = f.executar("consultar_sql", {"sql": "SELECT topico, texto FROM formulas WHERE pagina = 'Metas' "
                                                   "ORDER BY ordem", "objetivo": "t"})
        self.assertIsNone(p["erro"])
        self.assertEqual(r["linhas"], [[TITULO, "As metas."], ["Ritmo esperado", "Dias passados ÷ dias."]])
        # de novo na mesma pergunta: a mesma tabela, sem montar outra vez; e junto com as tabelas do recorte
        r, p = f.executar("consultar_sql", {"sql": "SELECT (SELECT COUNT(*) FROM formulas), (SELECT COUNT(*) > 0 "
                                                   "FROM vendedores)", "objetivo": "t"})
        self.assertEqual((p["erro"], r["linhas"], len(chamadas)), (None, [[3, True]], 1))
        # só leitura, como o resto
        _, p = f.executar("consultar_sql", {"sql": "DELETE FROM formulas", "objetivo": "t"})
        self.assertTrue(p["erro"])

    def test_outra_pergunta_nao_enxerga(self):
        a = criar_assistente(self.pasta, self.calc)
        recorte = a.recorte(None)
        f1 = Ferramentas(recorte, self.calc, a.cfg, None, extras=self.extras())
        f2 = Ferramentas(recorte, self.calc, a.cfg, None)  # outra pessoa, no mesmo recorte, sem a tabela
        sql = {"sql": "SELECT COUNT(*) FROM formulas", "objetivo": "t"}
        self.assertEqual(f1.executar("consultar_sql", sql)[0]["linhas"], [[3]])
        self.assertIn("formulas", f2.executar("consultar_sql", sql)[1]["erro"])
        self.assertNotIn("formulas", [r[0] for r in recorte.cursor().execute("SHOW TABLES").fetchall()])

    def test_tabela_que_o_acesso_nao_tem_diz_o_motivo(self):
        a = criar_assistente(self.pasta, self.calc)
        f = Ferramentas(a.recorte(None), self.calc, a.cfg, None,
                        extras=self.extras(negadas={"usuarios": "só o administrador vê os usuários do painel"}))
        _, p = f.executar("consultar_sql", {"sql": "SELECT * FROM usuarios", "objetivo": "t"})
        self.assertEqual(p["erro"], "só o administrador vê os usuários do painel")

    @unittest.skipUnless(TEM_XLSX, "sem o pacote XlsxWriter")
    def test_arquivo_com_a_tabela_de_quem_baixa(self):
        sql = 'SELECT assunto AS "Assunto", topico AS "Tópico" FROM formulas ORDER BY 1, 2'
        api = ClienteFalso([
            resposta(bloco_ferramenta("t1", "gerar_arquivo", {"formato": "excel", "titulo": "Regras", "descricao": "",
                                                              "sql": sql}), parada="tool_use"),
            resposta(bloco_texto("O arquivo traz os tópicos.")),
        ])
        a = criar_assistente(self.pasta, self.calc, cliente=api, conversas=ConversasFalsas())
        r = a.perguntar(USUARIO_ADMIN, None, "manda as regras", None, None, extras=self.extras())
        arquivo, = r["arquivos"]
        self.assertEqual(arquivo["linhas"], 3)
        # no download a tabela é montada de novo, com o acesso de quem baixa (aqui, só o que é geral)
        so_geral = TabelasExtras({"formulas": (COLUNAS, lambda: [ln for ln in self.LINHAS if ln[0] == "Geral"])})
        conteudo, _, _ = a.arquivo(USUARIO_ADMIN, arquivo, r["resposta"], None, None, extras=so_geral)
        self.assertEqual([ln["a"] for ln in ler_excel(conteudo, {"a": "Assunto"})], ["Dias úteis"])

    def test_instrucoes_falam_da_tabela(self):
        self.assertIn("formulas —", ESQUEMA)
        self.assertIn("# Como o painel calcula", INSTRUCOES)
        # a tabela de verdade cabe no recorte: uma página inteira, lida pelos tópicos
        a = criar_assistente(self.pasta, self.calc)
        reais = TabelasExtras({"formulas": (COLUNAS, lambda: Formulas().linhas(list(PAGINAS)))})
        f = Ferramentas(a.recorte(None), self.calc, a.cfg, None, extras=reais)
        r, p = f.executar("consultar_sql", {"sql": "SELECT DISTINCT pagina, assunto FROM formulas ORDER BY 1, 2",
                                            "objetivo": "t"})
        self.assertIsNone(p["erro"])
        self.assertEqual(len(r["linhas"]), len(TEXTOS))
        self.assertNotIn("aviso", r)


if __name__ == "__main__":
    unittest.main()
