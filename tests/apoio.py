"""Cache sintético, cliente falso da API e o banco de teste (nada aqui lê o ERP ou chama a internet).

Os testes com o banco precisam de um PostgreSQL de teste; sem ele, são pulados. Por exemplo:
    docker run --rm -e POSTGRES_PASSWORD=teste -p 5433:5432 postgres:18-alpine
    $env:BI_TESTE_POSTGRES = "postgresql://postgres:teste@localhost:5433/postgres"   (PowerShell)
    python -m unittest discover -s tests -t .
No PC, serve o PostgreSQL instalado (um banco só para os testes, ex.: createdb -U postgres bi_teste). Cada teste usa
um schema temporário, apagado no fim.
"""
from __future__ import annotations

import collections
import configparser
import copy
import datetime as dt
import importlib.util
import os
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace

import duckdb

from bi.assistente import Assistente
from bi.banco import Banco, BancoForaDoAr
from bi.cache import (TABELAS, TABELAS_BLOQUEIOS, TABELAS_BRINDES, TABELAS_CARTEIRA, TABELAS_CNPJ, TABELAS_COMISSAO,
                      TABELAS_COMISSAO_PROMOTORES, TABELAS_CREDITO, TABELAS_DETALHE, TABELAS_DEVOLUCOES_NOTAS, TABELAS_PARCELAS,
                      TABELAS_PARCELAS_DETALHE, TABELAS_PEDIDOS, TABELAS_PEDIDOS_DETALHE, TABELAS_PRAZOS, TABELAS_REDE,
                      TABELAS_FUNCIONARIOS, Cache)
from bi.configuracao import _valida, padrao
from bi.conversas import DETALHES, id_valido, titulo_de
from bi.metas import Calculadora

DSN = os.environ.get("BI_TESTE_POSTGRES")
TEM_PSYCOPG = importlib.util.find_spec("psycopg") is not None and importlib.util.find_spec("psycopg_pool") is not None

# Vendedores do padrão das metas: 124 = ES, 141 = BA, 85 = Edir.
ES, BA, EDIR = 124, 141, 85
NOMES = {ES: "Rubens", BA: "Thais", EDIR: "Edir"}
D = dt.date


class ConfiguracaoFixa:
    """As regras de Metas em memória, com a mesma interface de bi/configuracao.py (sem o banco)."""

    def __init__(self, cfg: dict | None = None):
        self._cfg = _valida(cfg or padrao())

    def atual(self) -> dict:
        return copy.deepcopy(self._cfg)

    def validar(self, novo: dict) -> dict:
        return _valida(novo)

    def salvar(self, novo: dict, autor=None) -> dict:
        self._cfg = _valida(novo)
        return self.atual()


class PlanilhaFalsa:
    def __init__(self, linhas):
        self._linhas, self.versao, self.aviso = linhas, 1, None

    def dados(self):
        return self._linhas


# Títulos a receber (id, cliente, vendedor do título, emissão, vencimento, quitação, quitado, total). Hoje, para o
# crédito, é o dia da extração: 01/10/2026 (inadimplente = em aberto com vencimento antes de 24/09).
TITULOS = [
    (101, 1, ES, D(2026, 8, 1), D(2026, 8, 29), D(2026, 8, 30), 1, 1000.0),   # 1 dia depois: pontual
    (102, 1, ES, D(2026, 8, 10), D(2026, 9, 7), D(2026, 9, 15), 1, 500.0),    # 8 dias: quitado com atraso
    (103, 1, ES, D(2026, 9, 2), D(2026, 9, 23), None, 0, 1300.0),             # 8 dias em aberto: inadimplente
    (104, 1, BA, D(2026, 9, 15), D(2026, 9, 24), None, 0, 200.0),             # 7 dias: vencido; vendedor da BA
    (105, 1, ES, D(2026, 9, 28), D(2026, 10, 26), None, 0, 400.0),            # a vencer
    (106, 1, ES, D(2025, 9, 5), D(2025, 10, 3), D(2025, 10, 10), 1, 600.0),   # 7 dias: ainda pontual; set/2025
    (201, 2, BA, D(2026, 9, 3), D(2026, 9, 3), None, 0, 2500.0),              # passa do limite
    (401, 4, EDIR, D(2026, 9, 5), D(2026, 10, 5), D(2026, 9, 30), 1, 700.0),  # pago antes do vencimento
    (402, 4, EDIR, D(7190, 12, 13), D(7190, 12, 13), D(2026, 1, 10), 1, 10.0),  # data digitada errada no ERP
]
LIMITES = [(1, 5000.0, "28 DIAS"), (2, 2000.0, "A VISTA"), (3, 1000.0, "07 DIAS"), (4, 0.0, None), (7, 0.0, None)]
# Os prazos do ERP (número, nome, inativo) e o número do prazo de cada cliente, que batem com LIMITES. "07 DIAS" e
# "7 DIAS" são opções diferentes; "300 DIAS" tem dois números ativos e nenhum cliente; o 27 está inativo.
PRAZOS_ERP = [(3, "A VISTA", 0), (2, "07 DIAS", 0), (51, "7 DIAS", 0), (7, "28 DIAS", 0), (21, "14 DIAS", 0),
              (225, "14 E 21 DIAS", 0), (27, "90 DIAS", 1), (42, "300 DIAS", 0), (82, "300 DIAS", 0)]
CLIENTES_PRAZO = [(1, 7), (2, 3), (3, 2)]
# Os funcionários ativos do ERP (número, CPF, empresa, setor) e os setores (número, nome), para a troca de setor do
# Custo Pessoal. Vazios por padrão: os testes do custo pessoal põem os deles.
FUNCIONARIOS_ERP: list = []
SETORES_ERP = [(5, "MANUTENCAO"), (7, "ALMOXARIFADO"), (9, "NAO USAR SETOR PADRAO"), (11, "PRODUCAO")]
# Parcelas (título, parcelas, pagas, já pago). Os títulos sem linha aqui são de uma parcela só, como os do ERP que
# não têm nada pago em parte. O 102 foi pago em 2 parcelas; o 103 é um boleto em 2 com a 1ª paga; o 105 recebeu
# R$ 100 numa parcela paga em parte.
PARCELAS = [(102, 2, 2, 500.0), (103, 2, 1, 650.0), (105, 1, 0, 100.0)]
# As mesmas parcelas uma a uma, para a página Inadimplência (id, título, número, vencimento, vencimento anterior, quitação,
# quitado, paga em parte, valor, recebido, juros, abatimento). O título que não está aqui tem uma parcela só, igual a ele
# (id = título × 10 + 1). O 102 pagou a 2ª com 8 dias de atraso e juros; o 103 deve a 2ª há 8 dias; o 105 teve o
# vencimento alterado (era 19/10) e R$ 100 pagos em parte.
PARCELAS_UMA_A_UMA = [
    (1021, 102, 1, D(2026, 8, 31), D(2026, 8, 31), D(2026, 9, 1), 1, 0, 250.0, 250.0, 0.0, 0.0),
    (1022, 102, 2, D(2026, 9, 7), D(2026, 9, 7), D(2026, 9, 15), 1, 0, 250.0, 250.0, 5.0, 0.0),
    (1031, 103, 1, D(2026, 9, 16), D(2026, 9, 16), D(2026, 9, 16), 1, 0, 650.0, 650.0, 0.0, 0.0),
    (1032, 103, 2, D(2026, 9, 23), D(2026, 9, 23), None, 0, 0, 650.0, 0.0, 0.0, 0.0),
    (1051, 105, 1, D(2026, 10, 26), D(2026, 10, 19), None, 0, 1, 400.0, 100.0, 0.0, 0.0),
]
# O bloqueio no cadastro do ERP (cliente, bloqueado, data, observação): a padaria (2) está bloqueada; o açougue (3) foi
# desbloqueado e ficou com a observação do bloqueio antigo. Quem não está aqui não tem bloqueio nem observação.
BLOQUEIOS = [(2, True, D(2026, 9, 20), "BLOQUEADO POR PERDA DE RECEBIMENTO DA NF 640001."),
             (3, False, D(2024, 4, 19), "VENDA SOMENTE A VISTA.\nAUTORIZADO PELO FINANCEIRO.")]

# O CNPJ (só os dígitos) de cada cliente no ERP: o do mercado (1) é o do Relato de tests/test_serasa.py.
CNPJS = [(1, "11222333000181"), (2, "22333444000155")]


def criar_calc(pasta: Path, fora: tuple[int, ...] = (), extras: bool = False, pedidos: bool = True,
               redes: dict[int, str] | None = None, rede: bool = True, credito: bool = True,
               parcelas: bool = True, carteira: bool = True, vigencias=(), retratos=(),
               metas_cli: dict | None = None, brindes: bool = True, linhas_brindes=(), comissao: bool = True,
               linhas_comissao=(), percentuais=(), comissao_promotores: bool = True, linhas_promotores=(),
               percentuais_promotores=(), promotores=(), pedidos_detalhe: bool = True, linhas_pedidos_detalhe=(),
               linhas_pedidos_itens=(),
               pedidos_extras=(), devolucoes_notas: bool = True, bloqueios: bool = True,
               linhas_bloqueios=BLOQUEIOS, vendas_extras=(), titulos_extras=(), parcelas_extras=(),
               clientes_extras=(), vendedores_extras=(), cnpj: bool = True, linhas_cnpj=CNPJS,
               parcelas_detalhe: bool = True, linhas_parcelas=None, prazos_titulos: dict | None = None,
               prazos: bool = True, prazos_erp=PRAZOS_ERP, clientes_prazo=CLIENTES_PRAZO, funcionarios: bool = True,
               funcionarios_erp=FUNCIONARIOS_ERP, setores_erp=SETORES_ERP) -> Calculadora:
    """extras: mais clientes (hotel, padaria, bloqueado, inativo, área sem dia), vendas de julho e pedidos de
    setembro, para os indicadores das campanhas. pedidos: False = cache sem a tabela de pedidos (versão anterior).
    redes: {cliente: nome da rede} (padrão: todos SEMANAL); rede: False = cache sem a tabela das redes.
    credito: False = cache sem os títulos a receber e os limites (ver TITULOS); parcelas: False = sem as parcelas.
    carteira: False = cache sem o histórico da carteira; vigencias e retratos: as linhas dele (vazio = ainda sem
    nenhum dia conferido). metas_cli: {(mês, vendedor): META CLIENTE} a mais na planilha de metas. brindes: False =
    cache sem a tabela dos brindes; linhas_brindes: as linhas dela (data, vendedor, cliente, tipo, produto, motivo,
    valor, quantidade). comissao: False = cache sem as tabelas da comissão; linhas_comissao: as vendas com a comissão
    gravada (data, vendedor, tipo, produto, valor, comissão); percentuais: a tabela (vendedor, produto, %).
    comissao_promotores: False = cache sem as tabelas da comissão de promotor; linhas_promotores: as linhas dela (tipo,
    data, promotor, vendedor da nota, tipo do cliente, produto, motivo, cancelada, valor, comissão);
    percentuais_promotores: (promotor, produto, %); promotores: (id, nome, inativo).
    pedidos_detalhe: False = cache sem os pedidos um a um e os itens deles; linhas_pedidos_detalhe: os cabeçalhos
    (vazias quando não vêm); linhas_pedidos_itens: os produtos deles (pedido, produto, quantidade, preço, preço de
    tabela, desconto, total). pedidos_extras: mais linhas do resumo dos pedidos (com extras), no formato de lá.
    devolucoes_notas: False = cache sem as devoluções nota a nota (com ela, cada devolução abaixo é uma nota).
    bloqueios: False = cache sem o bloqueio dos clientes no ERP; linhas_bloqueios: as linhas dela (ver BLOQUEIOS).
    cnpj: False = cache sem o CNPJ dos clientes; linhas_cnpj: as linhas dele (ver CNPJS).
    Para o Manejo da Base: vendas_extras (no formato das vendas daqui), titulos_extras e parcelas_extras (como TITULOS
    e PARCELAS), vendedores_extras (id, nome, id do supervisor, supervisor, inativo) e clientes_extras (id, nome,
    vendedor, cidade, UF, inativo, data do cadastro).
    parcelas_detalhe: False = cache sem as parcelas uma a uma (a Inadimplência conta por título); linhas_parcelas: as
    parcelas dos títulos divididos (padrão: PARCELAS_UMA_A_UMA; os outros títulos ganham uma parcela igual a eles);
    prazos_titulos: {título: prazo combinado} (padrão: "28 DIAS" em todos).
    prazos: False = cache sem os números dos prazos (a gravação no ERP não é oferecida); prazos_erp: os prazos do ERP
    (ver PRAZOS_ERP); clientes_prazo: (cliente, número do prazo).
    funcionarios: False = cache sem os funcionários e os setores do ERP (a troca de setor fica só no BI);
    funcionarios_erp: (número, CPF, empresa, setor); setores_erp: (número, nome)."""
    con = duckdb.connect(str(pasta / "cache.duckdb"))
    for nome, colunas in {**TABELAS, **TABELAS_DETALHE, **(TABELAS_PEDIDOS if pedidos else {}),
                          **(TABELAS_REDE if rede else {}), **(TABELAS_CREDITO if credito else {}),
                          **(TABELAS_PARCELAS if credito and parcelas else {}), **(TABELAS_CARTEIRA if carteira else {}),
                          **(TABELAS_BRINDES if brindes else {}), **(TABELAS_COMISSAO if comissao else {}),
                          **(TABELAS_COMISSAO_PROMOTORES if comissao_promotores else {}),
                          **(TABELAS_PEDIDOS_DETALHE if pedidos_detalhe else {}),
                          **(TABELAS_DEVOLUCOES_NOTAS if devolucoes_notas else {}),
                          **(TABELAS_BLOQUEIOS if bloqueios else {}), **(TABELAS_CNPJ if cnpj else {}),
                          **(TABELAS_PARCELAS_DETALHE if credito and parcelas_detalhe else {}),
                          **(TABELAS_PRAZOS if prazos else {}),
                          **(TABELAS_FUNCIONARIOS if funcionarios else {})}.items():
        con.execute(f"CREATE TABLE {nome} ({colunas})")
    # (data, vendedor, cliente, tipo, produto, valor, quantidade)
    vendas = [
        (D(2026, 9, 2), ES, 1, "CLIENTE", 32, 1000.0, 50.0),
        (D(2026, 9, 2), ES, 1, "CLIENTE", 27, 300.0, 10.0),
        (D(2026, 9, 15), ES, 3, "CLIENTE", 3643, 200.0, 20.0),   # 3643 vira 11469 (equivalência)
        (D(2026, 9, 20), ES, 7, "FUNCIONARIO", 32, 80.0, 4.0),   # código 7 de outro cadastro
        (D(2026, 9, 3), BA, 2, "CLIENTE", 32, 5000.0, 250.0),
        (D(2026, 9, 3), BA, 2, "CLIENTE", 999, 400.0, 1.0),      # produto que pode ficar "fora"
        (D(2026, 8, 10), BA, 2, "CLIENTE", 32, 4000.0, 200.0),
        (D(2026, 9, 5), EDIR, 4, "CLIENTE", 32, 700.0, 35.0),
    ]
    if extras:  # julho: frequência e preço médio
        vendas += [
            (D(2026, 7, 1), ES, 10, "CLIENTE", 32, 300.0, 10.0),
            (D(2026, 7, 3), ES, 10, "CLIENTE", 27, 50.0, 5.0),
            (D(2026, 7, 8), ES, 10, "CLIENTE", 32, 320.0, 10.0),
            (D(2026, 7, 14), ES, 11, "CLIENTE", 32, 640.0, 20.0),
            (D(2026, 7, 2), BA, 12, "CLIENTE", 32, 280.0, 10.0),
            (D(2026, 7, 20), BA, 12, "CLIENTE", 27, 90.0, 10.0),
        ]
    vendas += list(vendas_extras)
    con.executemany("INSERT INTO vendas_clientes_itens VALUES (?, ?, ?, ?, ?, ?, ?)", vendas)
    con.execute("INSERT INTO vendas_itens SELECT data, id_vendedor, id_produto, SUM(valor), SUM(quantidade) "
                "FROM vendas_clientes_itens GROUP BY ALL")
    con.execute("INSERT INTO vendas_clientes SELECT data, id_vendedor, id_cliente, tipocliente, 1 "
                "FROM vendas_clientes_itens GROUP BY ALL")
    con.execute("INSERT INTO vendas_clientes_mes SELECT date_trunc('month', data), id_cliente, tipocliente, id_produto, "
                "SUM(valor) FROM vendas_clientes_itens GROUP BY ALL")
    # (data, vendedor, cliente, tipo, produto, motivo, cancelada, valor, quantidade)
    devolucoes = [
        (D(2026, 9, 10), ES, 1, "CLIENTE", 32, 1, False, 100.0, 5.0),   # motivo 1 desconta
        (D(2026, 9, 11), ES, 1, "CLIENTE", 27, 3, False, 50.0, 2.0),    # motivo 3 não desconta
        (D(2026, 9, 12), BA, 2, "CLIENTE", 32, 2, True, 500.0, 25.0),   # cancelada não desconta
        (D(2026, 9, 13), BA, 2, "CLIENTE", 32, 2, False, 250.0, 12.0),
    ]
    con.executemany("INSERT INTO devolucoes_clientes_itens VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", devolucoes)
    con.execute("INSERT INTO devolucoes_itens SELECT data, id_vendedor, id_produto, id_motivo, cancelada, SUM(valor), "
                "SUM(quantidade) FROM devolucoes_clientes_itens GROUP BY ALL")
    if devolucoes_notas:  # (nota, número, série, emissão, entrada, vendedor, cliente, tipo, cancelada, produto, motivo, …)
        con.executemany(f"INSERT INTO devolucoes_notas VALUES ({', '.join('?' * 13)})", [
            (k, f"{640000 + k:06d}", "013", d, d, v, c, t, cc, p, m, val, q)
            for k, (d, v, c, t, p, m, cc, val, q) in enumerate(devolucoes, 1)])
    con.executemany("INSERT INTO produtos VALUES (?, ?, ?, ?, ?, ?)", [
        (32, "QUEIJO MUSSARELA 4KG", 1, "MUSSARELA", "KG", 0), (27, "MANTEIGA 200G", 2, "MANTEIGA", "UN", 0),
        (11469, "BEBIDA LACTEA 500G", 3, "BEBIDAS", "UN", 0), (3643, "BEBIDA LACTEA 540G", 3, "BEBIDAS", "UN", 1),
        (999, "CARROCERIA USADA", 9, "IMOBILIZADO", "UN", 0)])
    con.executemany("INSERT INTO vendedores VALUES (?, ?, ?, ?, ?)", [
        (ES, "RUBENS - ES", 3, "VALDIRENE", 0), (BA, "THAIS - CENTRAL", 7, "MARCOS", 0), (EDIR, "EDIR - PS", 8, "TERC", 0),
        *vendedores_extras])
    clientes = [(1, "MERCADO DO JOAO", ES), (2, "PADARIA DA MARIA", BA), (3, "ACOUGUE SAO JOSE", ES),
                (4, "MERCEARIA DO EDIR", EDIR), (7, "CLIENTE SETE", BA)]
    detalhes = [
        (1, "JOAO COMERCIO LTDA", "VILA VELHA", "ES", 1, "ROTA 1", 1, "MERCADO", 0, D(2020, 1, 1)),
        (2, "MARIA PAES LTDA", "PORTO SEGURO", "BA", 2, "ROTA 2", 2, "PADARIA", 0, D(2021, 1, 1)),
        (3, "SAO JOSE CARNES", "SERRA", "ES", 1, "ROTA 1", 3, "AÇOUGUE", 0, D(2022, 1, 1))]
    if extras:
        clientes += [(10, "POUSADA DO SOL", ES), (11, "HOTEL MAR", ES), (12, "PADARIA CENTRAL", BA),
                     (13, "PEDIDO BLOQUEADO - BAR DO ZE", BA), (14, "MERCADO FECHADO", ES)]
        detalhes += [
            (10, "SOL HOTELARIA", "VITORIA", "ES", 3, "ROTA 3 (SEXTA)", 4, "HOTEL E POUSADA", 0, D(2023, 1, 1)),
            (11, "MAR HOTEIS", "VITORIA", "ES", 3, "ROTA 3 (SEXTA)", 4, "HOTEL E POUSADA", 0, D(2023, 1, 1)),
            (12, "CENTRAL PAES", "PORTO SEGURO", "BA", 2, "ROTA 2", 2, "PADARIA", 0, D(2023, 1, 1)),
            (13, "ZE BAR", "PORTO SEGURO", "BA", 2, "ROTA 2", 5, "RESTAURANTE", 0, D(2023, 1, 1)),
            (14, "FECHADO LTDA", "SERRA", "ES", 1, "ROTA 1", 1, "MERCADO", 1, D(2023, 1, 1))]
        if pedidos:  # (data, vendedor do pedido, cliente, tipo, tipo do pedido, cancelada, pedidos, total)
            con.executemany("INSERT INTO pedidos_venda VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
                (D(2026, 9, 2), ES, 1, "CLIENTE", "PEDIDOVENDA", 0, 1, 1300.0),
                (D(2026, 9, 15), ES, 3, "CLIENTE", "PEDIDOVENDA", 0, 1, 200.0),
                (D(2026, 9, 16), ES, 3, "CLIENTE", "PEDIDOVENDA", 1, 1, 90.0),     # cancelado
                (D(2026, 9, 3), BA, 2, "CLIENTE", "PEDIDOVENDA", 0, 1, 5400.0),
                (D(2026, 9, 4), BA, 2, "CLIENTE", "ORCAMENTO", 0, 1, 100.0),        # não é pedido de venda
                (D(2026, 9, 10), ES, 12, "CLIENTE", "PEDIDOVENDA", 0, 1, 50.0),    # carteira da BA
                (D(2026, 9, 24), BA, 13, "CLIENTE", "PEDIDOVENDA", 0, 1, 70.0),    # bloqueado: o pedido conta
                (D(2026, 9, 5), ES, 10, "CLIENTE", "PEDIDOVENDA", 0, 1, 60.0),     # área sem dia: fica fora
                (D(2026, 9, 6), ES, 1, "FUNCIONARIO", "PEDIDOVENDA", 0, 1, 10.0),  # código de outro cadastro
                *pedidos_extras,
            ])
    clientes += [(c, nome, v) for c, nome, v, *_ in clientes_extras]
    detalhes += [(c, nome, cidade, uf, 1, "ROTA 1", 1, "MERCADO", inativo, cadastro)
                 for c, nome, _, cidade, uf, inativo, cadastro in clientes_extras]
    con.executemany("INSERT INTO clientes VALUES (?, ?, ?)", clientes)
    if rede:
        redes = {c: "SEMANAL" for c, _, _ in clientes} if redes is None else redes
        if redes:
            con.executemany("INSERT INTO clientes_rede VALUES (?, ?)", list(redes.items()))
    con.executemany("INSERT INTO clientes_detalhes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", detalhes)
    con.executemany("INSERT INTO motivos VALUES (?, ?)", [(1, "ERRO DE LANÇAMENTO"), (2, "RECUSA"), (3, "VENCIDO")])
    if credito:
        con.executemany("INSERT INTO titulos_receber VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [*TITULOS, *titulos_extras])
        con.executemany("INSERT INTO clientes_credito VALUES (?, ?, ?)", LIMITES)
        if parcelas:
            con.executemany("INSERT INTO titulos_parcelas VALUES (?, ?, ?, ?)", [*PARCELAS, *parcelas_extras])
        if parcelas_detalhe:
            divididas = list(PARCELAS_UMA_A_UMA if linhas_parcelas is None else linhas_parcelas)
            com_parcelas = {p[1] for p in divididas}
            unicas = [(t * 10 + 1, t, 1, venc, venc, quit_, quitado, 0, total, total if quitado else 0.0, 0.0, 0.0)
                      for t, _, _, _, venc, quit_, quitado, total in [*TITULOS, *titulos_extras] if t not in com_parcelas]
            con.executemany(f"INSERT INTO parcelas_receber VALUES ({', '.join('?' * 12)})", [*divididas, *unicas])
            con.executemany("INSERT INTO titulos_detalhes VALUES (?, ?, ?, ?)", [
                (t[0], 9000 + t[0], f"{t[0]:06d}", (prazos_titulos or {}).get(t[0], "28 DIAS"))
                for t in [*TITULOS, *titulos_extras]])
    if carteira and vigencias:
        con.executemany("INSERT INTO clientes_vigencias VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", list(vigencias))
    if carteira and retratos:
        con.executemany("INSERT INTO carteira_retratos VALUES (?, ?, ?, ?, ?)", list(retratos))
    if brindes and linhas_brindes:
        con.executemany("INSERT INTO brindes_clientes_itens VALUES (?, ?, ?, ?, ?, ?, ?, ?)", list(linhas_brindes))
    if pedidos_detalhe and linhas_pedidos_detalhe:
        con.executemany(f"INSERT INTO pedidos_venda_detalhe VALUES ({', '.join('?' * 18)})", list(linhas_pedidos_detalhe))
    if pedidos_detalhe and linhas_pedidos_itens:
        con.executemany("INSERT INTO pedidos_venda_itens VALUES (?, ?, ?, ?, ?, ?, ?)", list(linhas_pedidos_itens))
    if comissao and linhas_comissao:
        con.executemany("INSERT INTO comissoes_vendas VALUES (?, ?, ?, ?, ?, ?)", list(linhas_comissao))
    if comissao and percentuais:
        con.executemany("INSERT INTO comissoes_percentuais VALUES (?, ?, ?)", list(percentuais))
    if comissao_promotores and linhas_promotores:
        con.executemany(f"INSERT INTO comissoes_promotores VALUES ({', '.join('?' * 10)})", list(linhas_promotores))
    if comissao_promotores and percentuais_promotores:
        con.executemany("INSERT INTO comissoes_percentuais_promotores VALUES (?, ?, ?)", list(percentuais_promotores))
    if comissao_promotores and promotores:
        con.executemany("INSERT INTO promotores VALUES (?, ?, ?)", list(promotores))
    if bloqueios and linhas_bloqueios:
        con.executemany("INSERT INTO clientes_bloqueio VALUES (?, ?, ?, ?)", list(linhas_bloqueios))
    if cnpj and linhas_cnpj:
        con.executemany("INSERT INTO clientes_cnpj VALUES (?, ?)", list(linhas_cnpj))
    if prazos and prazos_erp:
        con.executemany("INSERT INTO prazos_erp VALUES (?, ?, ?)", list(prazos_erp))
    if prazos and clientes_prazo:
        con.executemany("INSERT INTO clientes_prazo VALUES (?, ?)", list(clientes_prazo))
    if funcionarios and funcionarios_erp:
        con.executemany("INSERT INTO funcionarios_erp VALUES (?, ?, ?, ?)", list(funcionarios_erp))
    if funcionarios and setores_erp:
        con.executemany("INSERT INTO setores_erp VALUES (?, ?)", list(setores_erp))
    con.executemany("INSERT INTO info VALUES (?, ?)", [
        ("data_ref", "2026-09-30"), ("extraido_em", "2026-10-01T08:00:00"), ("banco_mtime", "0"),
        ("banco_copia", "2026-10-01T07:00"), ("inicio", "2026-01-01")])
    con.close()

    ini = configparser.ConfigParser()
    ini.read_dict({"cache": {"arquivo": "cache.duckdb", "inicio": "2026-01-01"},
                   "banco": {"arquivo": str(pasta / "nao-existe.gdb")}})
    cache = Cache(ini, pasta)
    cfg = padrao()
    for pid in fora:
        cfg["produtos"][str(pid)] = {"grupo": "fora", "categoria": None}
    configuracao = ConfiguracaoFixa(cfg)
    metas = PlanilhaFalsa([
        {"mes": D(2026, 9, 1), "id_vendedor": ES, "vendedor": "RUBENS", "meta_fat": 2000.0, "meta_mus": 800.0,
         "meta_out": 1200.0, "meta_cli": 3.0},
        {"mes": D(2026, 9, 1), "id_vendedor": BA, "vendedor": "THAIS", "meta_fat": 6000.0, "meta_mus": 0.0,
         "meta_out": 0.0, "meta_cli": 2.0},
        *({"mes": mes, "id_vendedor": v, "vendedor": NOMES.get(v, str(v)).upper(), "meta_fat": 0.0, "meta_mus": 0.0,
           "meta_out": 0.0, "meta_cli": n} for (mes, v), n in (metas_cli or {}).items()),
    ])
    metas_prod = PlanilhaFalsa([
        {"mes": D(2026, 9, 1), "id_vendedor": BA, "vendedor": "THAIS", "id_produto": 32, "produto": "MUSSARELA",
         "meta_volume": 300.0}])
    return Calculadora(cache, metas, metas_prod, configuracao)


def config_ia(**valores) -> configparser.ConfigParser:
    ini = configparser.ConfigParser()
    ini.read_dict({"ia": {"chave": "sk-ant-teste", **{k: str(v) for k, v in valores.items()}}})
    return ini


def criar_assistente(pasta: Path, calc: Calculadora, cliente=None, conversas=None, registro=None, **ia) -> Assistente:
    return Assistente(config_ia(**ia), calc, lambda: dict(NOMES), registro or RegistroFalso(), cliente=cliente,
                      conversas=conversas)


class RegistroFalso:
    """Imita o registro de uso de bi/uso.py em memória."""

    def __init__(self):
        self.registros = []
        self.fora_do_ar = False

    def gravar(self, r):
        if self.fora_do_ar:
            raise BancoForaDoAr("banco de teste fora do ar")
        self.registros.append({**r, "quando": dt.datetime.now()})

    def contagem(self, usuario):
        hoje = dt.date.today()
        mes = [r for r in self.registros if (r["quando"].year, r["quando"].month) == (hoje.year, hoje.month)]
        dia = [r for r in mes if r["quando"].date() == hoje]
        custo = lambda rs: sum(r["uso"]["custo"] for r in rs)  # noqa: E731
        return {"perguntas_dia": sum(r["usuario"] == usuario for r in dia),
                "custo_dia": custo(r for r in dia if r["usuario"] == usuario),
                "custo_mes": custo(r for r in mes if r["usuario"] == usuario),
                "total_dia": custo(dia), "total_mes": custo(mes)}

    def por_pessoa(self):
        saida = {}
        for r in self.registros:
            p = saida.setdefault(r["usuario"], {"perguntas_dia": 0, "custo_dia": 0.0, "perguntas_mes": 0,
                                                "custo_mes": 0.0})
            p["perguntas_dia"] += 1
            p["perguntas_mes"] += 1
            p["custo_dia"] += r["uso"]["custo"]
            p["custo_mes"] += r["uso"]["custo"]
        return saida

    def resumo(self, dias):
        por = collections.Counter(r["login"] for r in self.registros)
        total = {"perguntas": len(self.registros), "custo": sum(r["uso"]["custo"] for r in self.registros)}
        return {"hoje": total, "mes": dict(total),
                "por_usuario": [{"login": k, "perguntas": n} for k, n in por.most_common()], "ultimas": []}


class ConversasFalsas:
    """Imita o histórico de bi/conversas.py em memória (os testes do Assistente não precisam do PostgreSQL)."""

    def __init__(self):
        self.dados = {}  # id -> {"usuario", "titulo", "mensagens"}
        self.fora_do_ar = False

    def _banco(self):
        if self.fora_do_ar:
            raise BancoForaDoAr("banco de teste fora do ar")

    def verificar(self):
        self._banco()

    def historico(self, usuario, id_):
        self._banco()
        c = self.dados.get(id_valido(id_))
        if not c or c["usuario"] != usuario:
            return None
        return [{"papel": m["papel"], "texto": m["texto"], **({"consultas": m["consultas"]} if m.get("consultas") else {})}
                for m in c["mensagens"]]

    def acrescentar(self, usuario, id_, pergunta, resposta):
        self._banco()
        c = self.dados.setdefault(id_, {"usuario": usuario, "titulo": titulo_de(pergunta), "mensagens": []})
        c["mensagens"] += [{"papel": "usuario", "texto": pergunta},
                           {"papel": "assistente", "texto": resposta["texto"], **{k: resposta.get(k) for k in DETALHES}}]
        return {"id": id_, "titulo": c["titulo"]}


# --- cliente falso da API ---------------------------------------------------------------
def bloco_texto(texto):
    return SimpleNamespace(type="text", text=texto)


def bloco_pensamento():
    return SimpleNamespace(type="thinking", thinking="", signature="assinatura")


def bloco_ferramenta(id_, nome, entrada):
    return SimpleNamespace(type="tool_use", id=id_, name=nome, input=entrada)


def resposta(*blocos, parada="end_turn", entrada=1000, saida=100, cache_leitura=0, cache_escrita=0):
    uso = SimpleNamespace(input_tokens=entrada, output_tokens=saida, cache_read_input_tokens=cache_leitura,
                          cache_creation_input_tokens=cache_escrita)
    return SimpleNamespace(content=list(blocos), stop_reason=parada, usage=uso, model="claude-opus-5-5",
                           id="msg_teste", _request_id="req_teste")


class ClienteFalso:
    """Imita client.beta.messages.create: devolve as respostas do roteiro e guarda cada pedido."""

    def __init__(self, roteiro):
        self.roteiro = list(roteiro)
        self.pedidos = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **pedido):
        # guarda uma cópia rasa da lista de mensagens: o assistente continua acrescentando nela depois
        self.pedidos.append({**pedido, "messages": list(pedido["messages"])})
        if not self.roteiro:
            raise AssertionError("o roteiro acabou")
        r = self.roteiro.pop(0)
        return r(pedido) if callable(r) else r


USUARIO_ADMIN = {"id": 1, "login": "admin", "nome": "Admin", "papel": "admin"}
USUARIO_VIS = {"id": 2, "login": "vis", "nome": "Visualizador", "papel": "visualizador"}


# --- banco de teste ---------------------------------------------------------------------
def config_postgres(dsn: str) -> configparser.ConfigParser:
    from psycopg.conninfo import conninfo_to_dict
    p = conninfo_to_dict(dsn)
    ini = configparser.ConfigParser()
    ini.read_dict({"postgres": {"host": p.get("host") or "localhost", "porta": p.get("port") or "5432",
                                "banco": p.get("dbname") or "postgres", "usuario": p.get("user") or "postgres",
                                "senha": p.get("password") or ""}})
    return ini


@unittest.skipUnless(DSN and TEM_PSYCOPG, "defina BI_TESTE_POSTGRES para testar com um PostgreSQL")
class BaseBanco(unittest.TestCase):
    """Cada teste num schema temporário. raiz: pasta de onde a migração 005 importa os arquivos (None = nada)."""

    raiz = None

    def setUp(self):
        self.schema = "teste_" + uuid.uuid4().hex[:10]
        self.banco = self.novo_banco(self.raiz)

    def novo_banco(self, raiz=None) -> Banco:
        return Banco(config_postgres(DSN), schema=self.schema, raiz=raiz)

    def tearDown(self):
        with self.banco._conexao() as con:
            con.execute(f'DROP SCHEMA IF EXISTS "{self.schema}" CASCADE')
        self.banco.fechar()

    def criar_usuario(self, login: str, papel: str = "visualizador", paginas: list[str] | None = None) -> int:
        """Direto na tabela (sem a conta demorada da senha): para testes que só precisam de um dono. paginas: as do
        visualizador (padrão: Metas e Assistente)."""
        with self.banco.conexao() as con:
            return con.execute("INSERT INTO usuarios (login, nome, papel, senha, paginas) VALUES (%s, %s, %s, 'x', "
                               "%s::text[]) RETURNING id",
                               [login, login.title(), papel,
                                None if papel == "admin" else paginas or ["metas", "assistente"]]).fetchone()[0]

    def contar(self, tabela: str, onde: str = "true") -> int:
        with self.banco.conexao() as con:
            return con.execute(f"SELECT count(*) FROM {tabela} WHERE {onde}").fetchone()[0]
