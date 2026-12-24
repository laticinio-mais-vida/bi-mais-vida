"""Custo pessoal (bi/custo_pessoal.py e bi/custo_pessoal_excel.py): a leitura do Extrato Mensal da folha (as linhas como
saem da posição na página, com os eventos de um lado, do outro e dos dois; o pró-labore; o resumo do INSS da empresa;
o que não é o extrato), a conta de cada pessoa (as colunas pelo código, o que fica fora, o estorno dos dias afastados,
as provisões, as taxas de INSS e FGTS do extrato), o total à parte, os grupos das duas visões, o casamento dos nomes da
planilha antiga, as planilhas que o RH envia, a gravação no banco (o extrato trocado, o cadastro, o PC que só avisa) e o
Excel.

As linhas seguem o formato do extrato real (com as colunas coladas como a pypdf as tira), com empresas, pessoas, CPFs e
valores inventados. A parte do banco usa o banco de teste (BI_TESTE_POSTGRES).
"""
from __future__ import annotations

import io
import unittest

from bi import custo_pessoal as cp
from bi import custo_pessoal_excel as cx
from tests.apoio import BaseBanco

CABECALHO = [
    "Empresa: QUEIJARIA BOA VISTA LTDA Página: 1/3",
    "CNPJ: 11.222.333/0001-81 Emissão: 03/12/2026",
    "Cálculo: Folha Mensal Horas: 16:19:46",
    "Competência: 11/2026",
    "Filiais: 1",
    "EXTRATO MENSAL",
]
ANA = [  # salário, salário-família, horas extras (dois eventos na mesma linha) e férias pagas
    "Empr.: 12/06/2020Adm:111.111.111-11 10 ANA PAULA SOUZA Trabalhando CPF:Situação:",
    "CeletistaVínculo: 220,00Horas Mês:133 Depto:CC:",
    "Cargo: 81 AUXILIAR DE PRODUCAO 2.000,00Salário:C.B.O: Filial: 1841505",
    "995 SALARIO FAMILIA 998 160,00 DP65,001,00 I.N.S.S. 7,50",
    "510 HORAS EXTRAS 50% 999 10,00 DP300,0020,00 IMPOSTO DE RENDA 7,50",
    "8781 DIAS NORMAIS P2.000,0030,00",
    "8783 DIAS FERIAS P500,0010,00",
    "ND: 1 Proventos: 2.865,00 Descontos: 170,00 Informativa: 224,00 Informativa Dedutora: 0 Líquido: 2.695,00",
    "NF: 1 Base INSS: 2.800,00 Base FGTS: Base IRRF:2.800,00 1.013,80Excedente INSS: 0,00 Valor FGTS: 224,00",
]
BETO = [  # afastado: os dias pagos e descontados de volta; periculosidade; um evento só do lado direito
    "Empr.: 01/02/2019Adm:222.222.222-22 11 BETO LIMA Afastado direitos integrais CPF:Situação:",
    "Cargo: 62 OPERADOR DE CALDEIRA 3.000,00Salário:C.B.O: Filial: 1862120",
    "8781 DIAS NORMAIS P1.500,0015,00",
    "8785 DIAS AFAST.INSS (P/DOENCA) P1.500,0015,00",
    "149 PERICULOSIDADE 998 120,00 DP900,0030,00 I.N.S.S. 7,50",
    "8801 1.500,00 DDESCONTO DIAS AFASTADOS 15,00",
    "ND: 0 Proventos: 3.900,00 Descontos: 1.620,00 Informativa: 192,00 Informativa Dedutora: 0 Líquido: 2.280,00",
    "NF: 0 Base INSS: 2.400,00 Base FGTS: Base IRRF:2.400,00 2.290,20Excedente INSS: 0,00 Valor FGTS: 192,00",
]
SOCIO = [
    "26 CARLOS DONO DA SILVAContr: 01/09/2011Adm:333.333.333-33 Trabalhando CPF:Situação:",
    "Cargo: 1 SOCIO 5.000,00Salário:C.B.O: Filial: 1123405",
    "9380 PRO-LABORE DIAS P5.000,0030,00",
    "ND: 0 Proventos: 5.000,00 Descontos: 550,00 Informativa: 0,00 Informativa Dedutora: 0 Líquido: 4.450,00",
    "NF: 0 Base INSS: 5.000,00 Base FGTS: Base IRRF:0,00 4.450,00Excedente INSS: 0,00 Valor FGTS: 0,00",
]
RESUMO = [
    "Totais por Centro de Custos Proventos Descontos Liquido",
    "1 4.1 - INDUSTRIA 11.765,00 2.340,00 9.425,00",
    "Empresa: QUEIJARIA BOA VISTA LTDA Página: 3/3",
    "FGTS, PIS e ISSINSS",
    "5.200,00Salário contribuição empregados: 5.200,00 Base do FGTS:",
    "416,00Salário contribuição contribuintes: 5.000,00 Valor do FGTS:",
    "0,00Base total: 10.200,00 Valor do FGTS Aprendiz:",
    "0,00Segurados: 400,00 Base FGTS Rescisório:",
    "0,00Empresa: 1.040,00 Valor FGTS Rescisório:",
    "0,00RAT: 104,00 Base FGTS Resc. mês ant.:",
    "0,00Contribuintes: 1.000,00 Valor FGTS Resc. mês ant.:",
    "0,00Base PIS:Terceiros: 156,00",
    "Total INSS: 2.700,00 0,00Base ISS:",
]
LINHAS = CABECALHO + ANA + BETO + SOCIO + RESUMO


def extrato(linhas=None, id_=1):
    d = cp.ler_linhas(linhas or LINHAS)
    return {**d, "id": id_, "unidade": cp.unidade_de(d)}


def xlsx(abas: dict[str, list[list]]) -> bytes:
    import xlsxwriter
    saida = io.BytesIO()
    wb = xlsxwriter.Workbook(saida, {"in_memory": True})
    for nome, linhas in abas.items():
        ws = wb.add_worksheet(nome)
        for i, linha in enumerate(linhas):
            for j, v in enumerate(linha):
                if v is not None:
                    ws.write(i, j, v)
    wb.close()
    return saida.getvalue()


class Leitura(unittest.TestCase):
    def test_cabecalho_pessoas_e_eventos(self):
        d = cp.ler_linhas(LINHAS)
        self.assertEqual((d["empresa"], d["documento"], d["estabelecimento"], d["competencia"]),
                         ("QUEIJARIA BOA VISTA LTDA", "11222333000181", "Filiais: 1", "2026-11"))
        ana, beto, socio = d["pessoas"]
        self.assertEqual((ana["codigo"], ana["nome"], ana["cpf"], ana["admissao"], ana["cargo"], ana["salario"]),
                         ("10", "ANA PAULA SOUZA", "11111111111", "12/06/2020", "AUXILIAR DE PRODUCAO", 2000.0))
        self.assertEqual(beto["situacao"], "Afastado direitos integrais")
        # dois eventos na mesma linha: os dois lados, com o valor e a referência de cada um
        self.assertIn(["995", "SALARIO FAMILIA", "P", 65.0, 1.0], ana["eventos"])
        self.assertIn(["998", "I.N.S.S.", "D", 160.0, 7.5], ana["eventos"])
        self.assertIn(["510", "HORAS EXTRAS 50%", "P", 300.0, 20.0], ana["eventos"])
        self.assertIn(["8801", "DESCONTO DIAS AFASTADOS", "D", 1500.0, 15.0], beto["eventos"])  # só o lado direito
        self.assertEqual((ana["proventos"], ana["base_inss"], ana["base_fgts"], ana["fgts"]),
                         (2865.0, 2800.0, 2800.0, 224.0))
        self.assertTrue(socio["pro_labore"])
        self.assertFalse(ana["pro_labore"])
        self.assertEqual(d["inss"], {"empresa": 1040.0, "rat": 104.0, "terceiros": 156.0, "senai": 0.0,
                                     "contribuintes": 1000.0, "base_total": 10200.0})
        self.assertEqual(d["avisos"], [])  # o resumo não vira evento de ninguém

    def test_proventos_que_nao_batem_viram_aviso(self):
        linhas = [s.replace("Proventos: 2.865,00", "Proventos: 2.900,00") for s in LINHAS]
        self.assertIn("ANA PAULA SOUZA: os proventos lidos (2865.00) não batem", cp.ler_linhas(linhas)["avisos"][0])

    def test_nao_e_o_extrato(self):
        with self.assertRaises(ValueError):
            cp.ler_linhas(["Relato - Pessoa Jurídica", "CNPJ 11.222.333/0001-81"])
        for ruim in (b"", b"isto nao e pdf"):
            with self.assertRaises(ValueError):
                cp.ler_extrato(ruim)

    def test_pdf_de_verdade(self):
        """As linhas remontadas pela posição na página, de um PDF feito com o texto do extrato."""
        from fpdf import FPDF
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=7)
        for s in LINHAS:
            pdf.cell(0, 4, s.replace("º", "o"), new_x="LMARGIN", new_y="NEXT")
        d = cp.ler_extrato(bytes(pdf.output()))
        self.assertEqual([p["nome"] for p in d["pessoas"]], ["ANA PAULA SOUZA", "BETO LIMA", "CARLOS DONO DA SILVA"])
        self.assertEqual(d["inss"]["empresa"], 1040.0)


class Conta(unittest.TestCase):
    def setUp(self):
        self.d = cp.ler_linhas(LINHAS)
        self.ana, self.beto, _ = self.d["pessoas"]

    def test_colunas_e_provisoes(self):
        v = cp.custo_da_pessoa(self.ana, 0.25)["valores"]
        self.assertEqual((v["salario"], v["salario_familia"], v["he50"], v["fora"]), (2000.0, 65.0, 300.0, 500.0))
        self.assertEqual(v["total_verbas"], 2365.0)  # as férias pagas ficam fora (a provisão vem embaixo)
        base = 2365.0 - 65.0  # sem salário-família e ajuda de custo, como na planilha
        self.assertAlmostEqual(v["ferias"], round(base / 12, 2))
        self.assertAlmostEqual(v["terco"], round(base / 36, 2))
        self.assertAlmostEqual(v["decimo"], round(base / 12, 2))
        self.assertAlmostEqual(v["inss"], round(base * 0.25, 2))  # a taxa do INSS sobre a base das provisões
        self.assertAlmostEqual(v["fgts"], round(base * 0.08, 2))  # a taxa do FGTS dela (224 / 2.800)
        self.assertAlmostEqual(v["multa"], round(base * 0.08 * 0.4, 2))
        soma = v["total_verbas"] + v["ferias"] + v["terco"] + v["decimo"] + v["inss"] + v["fgts"] + v["multa"]
        self.assertAlmostEqual(v["total"], soma, places=1)
        self.assertAlmostEqual(v["encargos_pct"], (v["total"] - 2365.0) / v["total"], places=3)

    def test_dias_afastados_descontados_saem_do_salario(self):
        v = cp.custo_da_pessoa(self.beto, 0.25)["valores"]
        self.assertEqual((v["salario"], v["periculosidade"]), (1500.0, 900.0))  # 1.500 + 1.500 - 1.500

    def test_provento_sem_coluna_e_taxa_de_rescisao(self):
        p = {**self.ana, "eventos": [["8781", "DIAS NORMAIS", "P", 1000.0, 30.0], ["4321", "NOVO", "P", 50.0, 0.0]],
             "fgts": 900.0, "base_fgts": 1050.0}
        c = cp.custo_da_pessoa(p, 0.0)
        self.assertEqual((c["valores"]["outros"], c["outros"]), (50.0, ["4321 NOVO"]))
        self.assertAlmostEqual(c["valores"]["fgts"], 1050.0 * 0.08)  # FGTS com o rescisório: a taxa normal

    def test_montar_a_parte_sem_setor_e_rateio(self):
        e = extrato()
        cad = {"11111111111": {"setor": "QUEIJO", "grupo": "FABRICACAO QUEIJOS"},
               "22222222222": {"setor": "Funcionários Mauro Sergio", "grupo": None}}
        r = cp.montar([e], cad)
        self.assertEqual([x["nome"] for x in r["linhas"]], ["BETO LIMA", "ANA PAULA SOUZA"])
        ana, beto = r["linhas"][1], r["linhas"][0]
        self.assertEqual((ana["setor"], ana["grupo"], ana["a_parte"]), ("QUEIJO", "FABRICACAO QUEIJOS", False))
        self.assertEqual((beto["grupo"], beto["a_parte"]), (cp.SEM_SETOR, True))
        self.assertEqual(r["pro_labore"], [{"nome": "CARLOS DONO DA SILVA", "unidade": "Queijaria Boa Vista Ltda",
                                            "valor": 5000.0, "inss": 1000.0}])
        fator = (1040 + 104 + 156) / (10200 - 5000)  # o INSS da empresa sobre a base total sem a do sócio
        self.assertAlmostEqual(ana["inss"], round((2365 - 65) * fator, 2))
        self.assertEqual(cp.somar(r["linhas"])["pessoas"], 2)

    def test_taxa_inss_vai_alem_do_teto(self):
        """A base de cada pessoa para no teto; a da empresa, não: a taxa sai da base total do resumo."""
        e = extrato([s.replace("0,00Base total: 10.200,00", "0,00Base total: 11.200,00") for s in LINHAS])
        self.assertAlmostEqual(cp.taxa_inss(e), 1300 / 6200)  # 1.000 acima do teto de alguém entram na base
        sem_resumo = {**e, "inss": {**e["inss"], "base_total": 0.0}}
        self.assertAlmostEqual(cp.taxa_inss(sem_resumo), 1300 / 5200)

    def test_agrupar_nas_duas_visoes(self):
        e1, e2 = extrato(id_=1), extrato([s.replace("Filiais: 1", "Filiais: 2") for s in LINHAS], id_=2)
        cad = {"11111111111": {"setor": "QUEIJO", "grupo": "FABRICA"}}
        linhas = cp.montar([e1, e2], cad)["linhas"]
        por_setor = cp.agrupar(linhas, "setor")
        self.assertEqual([g["nome"] for g in por_setor], ["Queijaria Boa Vista Ltda",
                                                          "Queijaria Boa Vista Ltda · filial 2"])
        self.assertEqual([s["nome"] for s in por_setor[0]["setores"]], ["QUEIJO", cp.SEM_SETOR])  # sem setor no fim
        por_grupo = cp.agrupar(linhas, "grupo")
        self.assertEqual([(g["nome"], g["total"]["pessoas"]) for g in por_grupo], [("FABRICA", 2), (cp.SEM_SETOR, 2)])

    def test_casar_nomes(self):
        pessoas = {"PABLO DELGADO BOMFIM": "1", "ERISNALDO DA CRUZ E SILVA": "2", "THAIS SANTOS": "3",
                   "THAIS SOUZA": "4"}
        r = cp.casar_nomes(["Pablo Delgado", "ERISNALDO DA CRUZ E SILVA", "ERISVALDO DA CRUZ E SILVA", "THAIS",
                            "JOSE NINGUEM"], pessoas)
        self.assertEqual(r["Pablo Delgado"], ("1", False))  # nome curto, de uma pessoa só
        self.assertEqual(r["ERISNALDO DA CRUZ E SILVA"], ("2", True))
        self.assertEqual(r["ERISVALDO DA CRUZ E SILVA"], ("2", False))  # parecido: vale menos que o igual
        self.assertIsNone(r["THAIS"])  # duas Thais: não escolhe
        self.assertIsNone(r["JOSE NINGUEM"])

    def test_competencia(self):
        self.assertEqual(str(cp.competencia_de("2026-11")), "2026-11-01")
        self.assertEqual(str(cp.competencia_de("11/2026")), "2026-11-01")
        for ruim in ("2026-13", "nov", ""):
            with self.assertRaises(ValueError):
                cp.competencia_de(ruim)


class Planilhas(unittest.TestCase):
    def test_relatorio_do_magis(self):
        b = xlsx({"Planilha1": [["QUEIJARIA BOA VISTA LTDA"], [],
                                ["Codigo Manad", "Nome Completo do Funcionario", "CPF", "Setor"],
                                ["10", "ANA PAULA SOUZA", "111.111.111-11", "FABRICA QUEIJO"],
                                ["11", "SEM CPF", "", "PORTARIA"]]})
        self.assertEqual(cp.setores_da_planilha(b), [{"cpf": "11111111111", "nome": "ANA PAULA SOUZA",
                                                      "setor": "FABRICA QUEIJO"}])
        with self.assertRaises(ValueError):
            cp.setores_da_planilha(xlsx({"A": [["Nome", "Telefone"]]}))
        with self.assertRaises(ValueError):
            cp.setores_da_planilha(b"nao e planilha")

    def test_planilha_antiga(self):
        b = xlsx({"FABRICACAO QUEIJOS": [["RELATÓRIO"], ["Codigo", "Funcionario", "FUNCAO"], [1, "ANA PAULA SOUZA", "AUX"],
                                         [None, "TOTAL", None]],
                  "TOTAL": [["Codigo", "Funcionario"], [1, "NINGUEM"]]})
        self.assertEqual(cp.grupos_da_planilha(b), [{"aba": "FABRICACAO QUEIJOS", "nome": "ANA PAULA SOUZA"}])


class Banco(BaseBanco):
    def setUp(self):
        super().setUp()
        self.usuario = {"id": self.criar_usuario("rh.teste", paginas=["custo_pessoal"]), "nome": "Rh Teste"}
        self.custo = cp.CustoPessoal(self.banco, ativo=True)
        self.ler = cp.ler_extrato
        cp.ler_extrato = lambda conteudo: cp.ler_linhas(conteudo.decode().split("\n"))  # o texto no lugar do PDF

    def tearDown(self):
        cp.ler_extrato = self.ler
        super().tearDown()

    def enviar(self, linhas=LINHAS):
        return self.custo.enviar(self.usuario, "\n".join(linhas).encode())

    def test_enviar_trocar_e_tabela(self):
        r = self.enviar()
        self.assertEqual((r["competencia"], r["pessoas"], r["substituiu"]), ("2026-11", 3, False))
        self.assertEqual(self.contar("rh_cadastro"), 2)  # as pessoas novas entram sem setor (o sócio não)
        self.assertTrue(self.enviar()["substituiu"])
        self.assertEqual(self.contar("rh_extratos"), 1)
        t = self.custo.tabela()
        self.assertEqual((t["competencia"], t["competencias"], len(t["linhas"]), len(t["pendentes"])),
                         ("2026-11", ["2026-11"], 2, 2))
        self.assertEqual(t["extratos"][0]["inss_empresa"], 1300.0)
        self.assertEqual(t["total"]["pessoas"], 2)

    def test_cadastro_e_importacoes(self):
        self.enviar()
        self.assertEqual(self.custo.salvar_cadastro(self.usuario, [{"cpf": "111.111.111-11", "setor": "QUEIJO"}]), 1)
        b = xlsx({"Planilha1": [["Codigo Manad", "Nome Completo do Funcionario", "CPF", "Setor"],
                                ["11", "BETO LIMA", "222.222.222-22", "CALDEIRA"]]})
        self.assertEqual(self.custo.importar_setores(self.usuario, b), {"gravados": 1, "lidos": 1})
        g = xlsx({"CAMPO": [["Funcionario"], ["ANA PAULA SOUSA"]],  # nome errado: parecido com o da Ana
                  "QUEIJOS": [["Funcionario"], ["ANA PAULA SOUZA"], ["FULANO DE FORA"]]})
        r = self.custo.importar_grupos(self.usuario, g)
        self.assertEqual((r["gravados"], r["sem_par"]), (1, ["FULANO DE FORA"]))
        cad = self.custo.cadastro()
        self.assertEqual((cad["11111111111"]["setor"], cad["11111111111"]["grupo"]), ("QUEIJO", "QUEIJOS"))
        self.assertEqual(cad["22222222222"]["setor"], "CALDEIRA")
        self.assertEqual(self.custo.tabela("2026-11")["pendentes"][0]["nome"], "BETO LIMA")  # sem grupo ainda
        with self.assertRaises(ValueError):
            self.custo.salvar_cadastro(self.usuario, [{"cpf": "123", "setor": "X"}])

    def test_extrato_faltando(self):
        self.enviar()
        self.enviar([s.replace("Filiais: 1", "Filiais: 2") for s in LINHAS])
        self.assertEqual(self.custo.tabela()["faltando"], [])
        filial = [e for e in self.custo.tabela()["extratos"] if "filial" in e["unidade"]][0]
        self.custo.excluir(filial["id"])
        self.assertEqual(self.custo.tabela()["faltando"], ["Queijaria Boa Vista Ltda · filial 2"])
        # o mês seguinte, com as duas: nada faltando; o anterior ao primeiro extrato não cobra ninguém
        dez = [s.replace("Competência: 11/2026", "Competência: 12/2026") for s in LINHAS]
        self.enviar(dez)
        self.assertEqual(self.custo.tabela("2026-12")["faltando"], ["Queijaria Boa Vista Ltda · filial 2"])
        self.enviar([s.replace("Filiais: 1", "Filiais: 2") for s in dez])
        self.assertEqual(self.custo.tabela("2026-12")["faltando"], [])

    def test_excluir_e_pc(self):
        self.enviar()
        id_ = self.custo.tabela()["extratos"][0]["id"]
        self.custo.excluir(id_)
        self.assertEqual(self.custo.tabela()["competencias"], [])
        with self.assertRaises(ValueError):
            self.custo.excluir(id_)
        pc = cp.CustoPessoal(self.banco, ativo=False)
        self.assertEqual(pc.tabela(), {"ativo": False, "aviso": cp.AVISO_PC})
        with self.assertRaises(ValueError):
            pc.enviar(self.usuario, b"%PDF")

    def test_excel(self):
        self.enviar()
        self.custo.salvar_cadastro(self.usuario, [{"cpf": "11111111111", "setor": "QUEIJO", "grupo": "QUEIJOS"},
                                                  {"cpf": "22222222222", "setor": "Funcionários Mauro Sergio"}])
        d = self.custo.tabela()
        import zipfile
        for visao in ("setor", "grupo"):
            z = zipfile.ZipFile(io.BytesIO(cx.documento(d, visao)))
            planilhas = z.read("xl/workbook.xml").decode()
            self.assertIn("Resumo", planilhas)
            self.assertIn("À parte", planilhas)  # o Beto (setor à parte) e o pró-labore
        self.assertEqual(cx.nome_arquivo("2026-11", "grupo"), "Custo pessoal - 11-2026 (como a planilha).xlsx")
        with self.assertRaises(ValueError):
            cx.documento({**d, "linhas": []}, "setor")

    def test_abas_do_excel(self):
        """Na visão por setor, "FILIAL ES - LOGISTICA" e "FILIAL ES - ESTOQUE" ficam numa aba "FILIAL ES", com o resto
        do nome na coluna SETOR; a empresa com poucos setores fica numa aba só."""
        p = lambda nome, setor, unidade: {"nome": nome, "setor": setor, "unidade": unidade, "a_parte": False,
                                          "grupo": None, "total": 1.0}
        lat = [p(f"L{i}", s, "Laticinio · filial 2" if i % 2 else "Laticinio")
               for i, s in enumerate(["FILIAL ES - LOGISTICA", "FILIAL ES - ESTOQUE", "CALDEIRA", "PORTARIA", "USINA",
                                      "ENVASE", "LABORATORIO", "EMBALAGEM", "FILIAL ES - LOGISTICA"])]
        transp = [p("T1", "MOTORISTA", "Transportadora"), p("T2", "MATRIZ", "Transportadora")]
        abas = cx.abas({"linhas": lat + transp}, "setor")
        nomes = [a["nome"] for a in abas]
        self.assertEqual(nomes.count("FILIAL ES"), 1)
        filial = next(a for a in abas if a["nome"] == "FILIAL ES")
        self.assertEqual(sorted(x["setor_aba"] for x in filial["linhas"]), ["ESTOQUE", "LOGISTICA", "LOGISTICA"])
        self.assertEqual(nomes[-1], "Transportadora")  # menos gente: depois da Laticínio, numa aba só
        self.assertEqual(len(abas[-1]["linhas"]), 2)


if __name__ == "__main__":
    unittest.main()
