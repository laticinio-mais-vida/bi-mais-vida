"""Cache local (DuckDB) com os dados do ERP que as páginas do painel usam.

A extração lê a cópia do Firebird numa transação somente leitura, agrega por dia/vendedor/produto (e, para o
Assistente, também por cliente) e grava um arquivo novo; só depois troca o cache em uso. Enquanto atualiza, o painel continua respondendo com o
cache anterior. As regras (grupos de produto, motivos de devolução, equivalências) NÃO são aplicadas aqui:
ficam para a hora do cálculo, então mudar a configuração não exige extrair de novo.
"""
from __future__ import annotations

import configparser
import datetime as dt
import logging
import os
import threading
import time
from pathlib import Path

import duckdb
import pandas as pd

log = logging.getLogger("bi.cache")
SENHA_EXEMPLO = "COLOQUE_A_SENHA_AQUI"  # a de config.exemplo.ini


class SemSenhaDoBanco(RuntimeError):
    pass


# As tabelas do ERP que a extração lê (Cache._extrair). No banco de produção, o usuário do Firebird do coletor recebe
# GRANT SELECT só nelas, e o teste de conexão confere uma a uma (bi/coletor.py). tests/test_cache.py garante que a lista
# acompanha o SQL da extração: consulta em tabela nova sem pôr o nome aqui faz o teste falhar.
TABELAS_ERP = (
    "AREASCOMERCIAIS", "BRINDES", "CLIENTES", "CONFIGCOMISSAOVENDEDOR", "CONTASRECEBER", "DEVOLUCOESVENDA",
    "FUNCIONARIOS", "LINHASPRODUCAO", "LISTABRINDE", "LISTADEVOLUCAOVENDA", "LISTAPEDIDOVENDA", "LISTAVENDA", "MOTIVODEVOLUCAO",
    "OPCAOPAGAMENTO", "PARCELASCONTASRECEBER", "PEDIDOVENDAS", "PRODUTOS", "PROMOTORES", "REDES", "SEGMENTO",
    "SETORES", "STATUSPEDIDO", "SUPERVISOR", "VENDAS", "VENDEDORES",
)

TABELAS = {
    "vendas_itens": "data DATE, id_vendedor INTEGER, id_produto INTEGER, valor DOUBLE, quantidade DOUBLE",
    "vendas_clientes": "data DATE, id_vendedor INTEGER, id_cliente INTEGER, tipocliente VARCHAR, vendas INTEGER",
    # venda bruta por mês, cliente e produto: as Projeções somam pelo vendedor do cliente (a carteira). Venda a
    # funcionário, fornecedor ou produtor (tipocliente) usa o código do cadastro deles, não o de CLIENTES.
    "vendas_clientes_mes": "mes DATE, id_cliente INTEGER, tipocliente VARCHAR, id_produto INTEGER, valor DOUBLE",
    "devolucoes_itens": ("data DATE, id_vendedor INTEGER, id_produto INTEGER, id_motivo INTEGER, "
                         "cancelada BOOLEAN, valor DOUBLE, quantidade DOUBLE"),
    "produtos": "id INTEGER, nome VARCHAR, id_linha INTEGER, linha VARCHAR, unidade VARCHAR, inativo INTEGER",
    "vendedores": "id INTEGER, nome VARCHAR, id_supervisor INTEGER, supervisor VARCHAR, inativo INTEGER",
    "clientes": "id INTEGER, nome VARCHAR, id_vendedor INTEGER",
    "motivos": "id INTEGER, nome VARCHAR",
    "info": "chave VARCHAR, valor VARCHAR",
}
# Detalhe por cliente e por dia, para a página Assistente (venda líquida de cada cliente). Fica fora de TABELAS: um
# cache sem estas tabelas continua valendo para Metas e Projeções, e o VPS com o código anterior aceita o pacote
# novo (só confere as tabelas que conhece). Os totais batem com vendas_itens e devolucoes_itens.
TABELAS_DETALHE = {
    "vendas_clientes_itens": ("data DATE, id_vendedor INTEGER, id_cliente INTEGER, tipocliente VARCHAR, "
                              "id_produto INTEGER, valor DOUBLE, quantidade DOUBLE"),
    "devolucoes_clientes_itens": ("data DATE, id_vendedor INTEGER, id_cliente INTEGER, tipocliente VARCHAR, "
                                  "id_produto INTEGER, id_motivo INTEGER, cancelada BOOLEAN, valor DOUBLE, "
                                  "quantidade DOUBLE"),
    # Sem CPF/CNPJ, telefone ou endereço: estes dados vão para a IA do Assistente. O limite de crédito fica à parte,
    # em TABELAS_CREDITO.
    "clientes_detalhes": ("id INTEGER, razao_social VARCHAR, cidade VARCHAR, uf VARCHAR, id_area INTEGER, "
                          "area VARCHAR, id_segmento INTEGER, segmento VARCHAR, inativo INTEGER, data_cadastro DATE"),
}
# Pedidos de venda (PEDIDOVENDAS), para a efetividade das campanhas da Gestão (pedidos ÷ visitas esperadas, como no
# Power BI). Também opcional, como o detalhe: um cache sem ela vale para o resto, e a efetividade avisa que falta.
TABELAS_PEDIDOS = {
    "pedidos_venda": ("data DATE, id_vendedor INTEGER, id_cliente INTEGER, tipocliente VARCHAR, tipopedido VARCHAR, "
                      "cancelada INTEGER, pedidos INTEGER, total DOUBLE"),
}
# Os pedidos um a um (PEDIDOVENDAS, de venda e de brinde, cancelados com a marca) e os produtos de cada um
# (LISTAPEDIDOVENDA), para consultar pedido a pedido; o resumo acima continua só para a efetividade. Sem endereço,
# coordenadas, observação ou usuários. id_venda aponta para VENDAS (pedido de venda faturado) e id_brinde para BRINDES
# (pedido de brinde, status B): no ERP os dois ficam em PEDIDOVENDAS.ID_VENDA. nota_fiscal é o número da nota dessa venda
# ou desse brinde (VENDAS/BRINDES.NOTAFISCAL), em texto como no ERP ("055770"); de 2024 a nov/2026 nenhum número se
# repete, nem entre as séries 013 e 017, então ele sozinho identifica a nota. O total do pedido é a soma do total dos
# itens. A unidade fica a do cadastro (produtos): quando o item tem uma, é a mesma (fora 6 em 936 mil itens desde 2024),
# e nos meses recentes ela quase sempre vem vazia. Opcional como os pedidos.
TABELAS_PEDIDOS_DETALHE = {
    "pedidos_venda_detalhe": ("id INTEGER, data DATE, criado_em TIMESTAMP, entrega DATE, id_cliente INTEGER, "
                              "tipocliente VARCHAR, id_vendedor INTEGER, tipopedido VARCHAR, status VARCHAR, "
                              "status_nome VARCHAR, cancelada BOOLEAN, origem VARCHAR, id_venda INTEGER, "
                              "id_brinde INTEGER, nota_fiscal VARCHAR, total DOUBLE, desconto DOUBLE, "
                              "peso_liquido DOUBLE"),
    "pedidos_venda_itens": ("id_pedido INTEGER, id_produto INTEGER, quantidade DOUBLE, preco DOUBLE, "
                            "preco_tabela DOUBLE, desconto DOUBLE, total DOUBLE"),
}
# O status B (pedido de brinde que virou brinde) não está na tabela de status do ERP (STATUSPEDIDO).
STATUS_FORA_DO_ERP = {"B": "Brinde"}
DIAS_PEDIDOS_FUTUROS = 30  # pedido para entregar nos próximos dias entra; data mais longe é erro de digitação
# Gravadas nesta ordem e sem índice: a consulta de um pedido ou de um período pula os blocos de fora dele tão rápido
# quanto com índice (~1 ms), e o índice dos itens dobraria o tamanho delas no pacote que vai ao VPS (+15 MB).
ORDEM = {"pedidos_venda_detalhe": "data, id", "pedidos_venda_itens": "id_pedido", "devolucoes_notas": "data, id_devolucao"}
# A rede de cada cliente (CLIENTES.ID_REDE -> REDES.NOME). As redes SEMANAL, QUINZENAL e MENSAL são a frequência de
# compra, para as visitas esperadas da efetividade. Opcional como os pedidos: sem ela, todo cliente conta como semanal.
TABELAS_REDE = {
    "clientes_rede": "id INTEGER, rede VARCHAR",
}
# Crédito, para a página Reavaliação de Crédito (e o Assistente de quem tem a página). Os títulos a receber de venda
# a cliente que não foram cancelados (o filtro de todas as medidas da página no Power BI), desde o primeiro, e o
# limite e o prazo (OPCAOPAGAMENTO) de cada cliente. Opcional como os pedidos.
TABELAS_CREDITO = {
    "titulos_receber": ("id INTEGER, id_cliente INTEGER, id_vendedor INTEGER, emissao DATE, vencimento DATE, "
                        "quitacao DATE, quitado INTEGER, total DOUBLE"),
    "clientes_credito": "id INTEGER, limite DOUBLE, prazo VARCHAR",
}
# As parcelas de cada título (PARCELASCONTASRECEBER): quantas são, quantas já foram quitadas e quanto do título já foi
# pago (o valor das parcelas quitadas mais o que entrou numa parcela paga em parte; juros e abatimento ficam fora).
# Grupo à parte do crédito: um cache sem ela (PC com o código anterior) vale, e a página conta tudo como não pago.
TABELAS_PARCELAS = {
    "titulos_parcelas": "id INTEGER, parcelas INTEGER, pagas INTEGER, pago DOUBLE",
}
# O histórico da carteira (bi/carteira.py): os trechos de cada cliente ativo e os dias conferidos. Não vem do ERP: o PC
# registra no PostgreSQL a cada extração e copia para o cache, que leva ao VPS. Opcional como os pedidos: sem ela, a
# cobertura da positivação dos meses do histórico espera os dados.
TABELAS_CARTEIRA = {
    "clientes_vigencias": ("id_cliente INTEGER, de DATE, ate DATE, id_vendedor INTEGER, bloqueado BOOLEAN, uf VARCHAR, "
                           "id_area INTEGER, area VARCHAR, segmento VARCHAR"),
    "carteira_retratos": "data DATE, ativos INTEGER, entradas INTEGER, saidas INTEGER, trocas INTEGER",
}
# Brindes (BRINDES + LISTABRINDE) não cancelados, por dia, cliente, produto e motivo, para a premiação dos supervisores
# (página Premiações): o Power BI desconta os brindes do faturamento líquido e conta os de motivo impróprio (ex.:
# "Brinde - vencido") nas devoluções impróprias. Opcional como os pedidos: sem ela, a página avisa e conta sem brindes.
TABELAS_BRINDES = {
    "brindes_clientes_itens": ("data DATE, id_vendedor INTEGER, id_cliente INTEGER, tipocliente VARCHAR, "
                               "id_produto INTEGER, id_motivo INTEGER, valor DOUBLE, quantidade DOUBLE"),
}
# As devoluções nota a nota (DEVOLUCOESVENDA + LISTADEVOLUCAOVENDA), para a página Devoluções contar as notas devolvidas
# e listar cada uma. id_devolucao identifica a nota: o número (NUMDOCUMENTO) se repete entre clientes, porque a nota da
# devolução imprópria é a do próprio cliente (séries 1, 2, 3…), e a da devolução na entrega é a nossa (013 e 017).
# emissao é a data da nota (DATA) e data é a da entrada, a mesma de devolucoes_clientes_itens, que tem os mesmos totais.
# A venda de origem (ID_VENDA) fica fora: só vem preenchida desde ago/26, e quase só no vencido. Opcional como os pedidos:
# sem ela, a página conta cada cliente num dia como uma nota.
TABELAS_DEVOLUCOES_NOTAS = {
    "devolucoes_notas": ("id_devolucao INTEGER, nota VARCHAR, serie VARCHAR, emissao DATE, data DATE, "
                         "id_vendedor INTEGER, id_cliente INTEGER, tipocliente VARCHAR, cancelada BOOLEAN, "
                         "id_produto INTEGER, id_motivo INTEGER, valor DOUBLE, quantidade DOUBLE"),
}
# Comissão dos vendedores (aba Comissão das Premiações). O ERP grava em cada item de venda o % do vendedor para o produto
# naquele dia e o valor da comissão (LISTAVENDA.VALORCOMISSAO = valor do item × %); a devolução não tem o valor e o
# brinde não tem nem o %, então vem também a tabela atual de percentuais (CONFIGCOMISSAOVENDEDOR, linhas de vendedor).
# Opcional como os pedidos: sem ela, a aba avisa que a comissão ainda não chegou.
TABELAS_COMISSAO = {
    "comissoes_vendas": ("data DATE, id_vendedor INTEGER, tipocliente VARCHAR, id_produto INTEGER, valor DOUBLE, "
                         "comissao DOUBLE"),
    "comissoes_percentuais": "id_vendedor INTEGER, id_produto INTEGER, pct DOUBLE",
}
# A comissão de promotor (também da aba Comissão). A empresa usa o promotor da venda para a comissão dividida: o vendedor
# que passa um cliente para a central continua ganhando, como promotor ("SAMIRA - VENDA CALL CENTER"), nas vendas que a
# central faz a ele; e há as promotoras ("JAMILLE PROMOTOR"). O ERP grava em cada item de venda o % do promotor
# (LISTAVENDA.COMISSAOPROMOTOR) e um valor (VALORCOMISSAOPROMOTOR) que às vezes vem errado; o relatório de comissão, que o
# RH paga, usa valor do item × o %, e comissao também. tipo: venda (não cancelada), devolucao (pela data de entrada, com a marca de cancelada, como devolucoes_clientes_itens) ou
# brinde (não cancelado, com cliente, como brindes_clientes_itens): só as de cliente com promotor, e só dos promotores com
# comissão (% na tabela ou algum valor gravado). id_vendedor é o vendedor da nota (a central). Vêm também a tabela de % de hoje dos promotores (CONFIGCOMISSAOVENDEDOR, linhas de promotor), para as
# devoluções e os brindes, e os nomes: a ligação do promotor ao vendedor que recebe fica em Premiações › Configurar, porque
# o ERP não tem. Grupo à parte da comissão das vendas: o site com o código anterior aceita o pacote. Opcional como os
# pedidos: sem ele, a aba mostra só a comissão das vendas e avisa.
TABELAS_COMISSAO_PROMOTORES = {
    "comissoes_promotores": ("tipo VARCHAR, data DATE, id_promotor INTEGER, id_vendedor INTEGER, tipocliente VARCHAR, "
                             "id_produto INTEGER, id_motivo INTEGER, cancelada BOOLEAN, valor DOUBLE, comissao DOUBLE"),
    "comissoes_percentuais_promotores": "id_promotor INTEGER, id_produto INTEGER, pct DOUBLE",
    "promotores": "id INTEGER, nome VARCHAR, inativo INTEGER",
}
# O bloqueio do cliente no cadastro do ERP (CLIENTES.BLOQUEADO, DATABLOQUEADO e OBSBLOQUEADO), para a Reavaliação de
# Crédito: só os clientes bloqueados ou com alguma observação no campo do bloqueio (quem foi desbloqueado costuma ficar com
# a observação). O ERP não guarda o histórico: é o de agora. data é a DATABLOQUEADO (o "zero" do ERP, 30/12/1899, vira
# nulo). Fica fora de TABELAS_CREDITO para o site com o código anterior aceitar o pacote: opcional como os pedidos, e sem
# ela a página avisa.
TABELAS_BLOQUEIOS = {
    "clientes_bloqueio": "id INTEGER, bloqueado BOOLEAN, data DATE, observacao VARCHAR",
}
# O CNPJ de cada cliente (CLIENTES.CGC, só os 14 dígitos), para ligar a análise de um cadastro novo da Reavaliação de
# Crédito (bi/capa_credito.py) ao cliente quando ele entra no ERP. O CPF de pessoa física (11 dígitos) fica de fora.
# Tabela à parte, que o Assistente não lê: CPF e CNPJ não vão para a IA. Opcional como os pedidos: sem ela, a análise
# espera a próxima atualização para aparecer na página do cliente.
TABELAS_CNPJ = {
    "clientes_cnpj": "id INTEGER, cnpj VARCHAR",
}
# As parcelas uma a uma (PARCELASCONTASRECEBER), para a página Inadimplência: cada parcela conta pelo próprio vencimento e
# pelo que falta pagar (valor − recebido), e não pelo vencimento da última parcela do título. São as dos mesmos títulos de
# titulos_receber (id_titulo), que dá o cliente, o vendedor e a emissão. quitacao só vale com quitado = 1; parcial é a
# marca do ERP de parcela paga em parte (o ERP não guarda a data desse pagamento); vencimento_anterior é o vencimento de
# antes da última alteração (o ERP só guarda um); juros e abatimento são os do pagamento. titulos_detalhes traz, por
# título, a venda de origem (VENDAS.ID_VENDA, a mesma de pedidos_venda_detalhe.id_venda), o número da nota em texto e o
# prazo combinado (o nome da OPCAOPAGAMENTO do título: "14 E 21 DIAS"). Grupo à parte do crédito, para não mudar as colunas
# de titulos_receber (o site com o código anterior recusaria o pacote). Opcional como os pedidos: sem ele, a página conta
# por título e avisa. Gravadas em ordem e sem índice, como os pedidos um a um.
TABELAS_PARCELAS_DETALHE = {
    "parcelas_receber": ("id INTEGER, id_titulo INTEGER, numero INTEGER, vencimento DATE, vencimento_anterior DATE, "
                         "quitacao DATE, quitado INTEGER, parcial INTEGER, valor DOUBLE, recebido DOUBLE, juros DOUBLE, "
                         "abatimento DOUBLE"),
    "titulos_detalhes": "id INTEGER, id_venda INTEGER, nota VARCHAR, prazo VARCHAR",
}
ORDEM.update({"parcelas_receber": "vencimento, id", "titulos_detalhes": "id"})
# O número do prazo de cada cliente (CLIENTES.ID_OPCAOPAGAMENTO; quem não tem prazo fica de fora) e todos os prazos do ERP
# (OPCAOPAGAMENTO: número, nome e se está inativo), para a gravação do limite e do prazo no ERP (bi/gravacao.py): o
# cadastro guarda o número, e clientes_credito só traz o nome (há nomes repetidos). Grupo à parte do crédito, para o site
# com o código anterior aceitar o pacote. Opcional como os pedidos: sem ele, a página de crédito não oferece a gravação.
TABELAS_PRAZOS = {
    "clientes_prazo": "id INTEGER, id_prazo INTEGER",
    "prazos_erp": "id INTEGER, nome VARCHAR, inativo INTEGER",
}
# Os funcionários ativos do ERP (FUNCIONARIOS com INATIVO vazio ou 0) e os setores (SETORES), para a troca de setor da
# página Custo Pessoal (bi/gravacao_setor.py): a pessoa dos extratos da folha é achada pelo CPF, e a troca vai para o
# cadastro dela no ERP (ID_SETOR). Só o número, os 11 dígitos do CPF, a empresa (ID_EMPRESA, o estabelecimento:
# matriz, filial…) e o setor: sem nome, cargo, salário, endereço ou contato. Os inativos ficam de fora: um CPF pode ter
# um cadastro antigo, de quando a pessoa era de outra empresa, que não é mudado. Fora do recorte do Assistente (o CPF
# não vai para a IA). Grupo à parte, para o site com o código anterior aceitar o pacote; opcional como os pedidos: sem
# ele, a troca de setor fica só no BI.
TABELAS_FUNCIONARIOS = {
    "funcionarios_erp": "id INTEGER, cpf VARCHAR, id_empresa INTEGER, id_setor INTEGER",
    "setores_erp": "id INTEGER, nome VARCHAR",
}
MAX_OBSERVACAO = 2000  # caracteres da observação do bloqueio (no ERP, a maior tem menos de 300)
# Todas as tabelas do cache, com as colunas.
TODAS = {**TABELAS, **TABELAS_DETALHE, **TABELAS_PEDIDOS, **TABELAS_PEDIDOS_DETALHE, **TABELAS_REDE, **TABELAS_CREDITO,
         **TABELAS_PARCELAS, **TABELAS_CARTEIRA, **TABELAS_BRINDES, **TABELAS_DEVOLUCOES_NOTAS, **TABELAS_COMISSAO,
         **TABELAS_COMISSAO_PROMOTORES, **TABELAS_BLOQUEIOS, **TABELAS_CNPJ, **TABELAS_PARCELAS_DETALHE,
         **TABELAS_PRAZOS, **TABELAS_FUNCIONARIOS}
# As que ficam na memória até o fim da extração, porque o resto dela usa: o último dia com venda sai de vendas_itens, a
# carteira sai do cadastro, e info só fica pronta no fim. As outras vão para o cache novo assim que são lidas: as
# ~5 milhões de linhas da extração inteira, juntas na memória, passavam de 1,8 GB.
NA_MEMORIA = frozenset({"info", "vendas_itens", "clientes", "clientes_detalhes"})
GRAVADA = object()  # no lugar das linhas de uma tabela que já está no cache novo


class _FalhaAoGravar(BaseException):
    """O cache novo não aceitou uma tabela. Não é Exception de propósito: os grupos opcionais da extração toleram uma
    leitura do ERP que falha (o cache sai sem aquela tabela), mas uma gravação que falha para a extração inteira."""


class _Dados(dict):
    """Os dados da extração, tabela -> linhas. A tabela que não é de NA_MEMORIA vai para o cache novo na hora em que é
    posta aqui (`gravar`), e no lugar das linhas fica GRAVADA."""

    def __init__(self, gravar):
        super().__init__()
        self._gravar = gravar

    def __setitem__(self, nome, linhas):
        if nome in TODAS and nome not in NA_MEMORIA and linhas is not GRAVADA:
            try:
                self._gravar(nome, linhas)
            except Exception as e:
                raise _FalhaAoGravar(f"não deu para gravar {nome} no cache novo: {e}") from e
            linhas = GRAVADA
        super().__setitem__(nome, linhas)

    def update(self, *outros, **nomes):  # o dict.update não passa pelo __setitem__
        for nome, linhas in dict(*outros, **nomes).items():
            self[nome] = linhas


def _data(v):
    if isinstance(v, dt.datetime):
        return v.date()
    return v


def _data_erp(v):
    """Uma data de cadastro do ERP: sem a hora, e o "zero" dele (30/12/1899) ou outra de antes de 1901 vira nulo."""
    d = _data(v)
    return d if isinstance(d, dt.date) and d.year > 1900 else None


def cnpj_digitos(v) -> str | None:
    """Os 14 dígitos de um CNPJ ("12.345.678/0001-90", digitado com ou sem pontos); CPF, vazio ou outra coisa -> None."""
    if v is None:
        return None
    if isinstance(v, bytes):
        v = v.decode("cp1252", "replace")
    digitos = "".join(c for c in str(v) if c.isdigit())
    return digitos if len(digitos) == 14 and digitos != "0" * 14 else None


def _texto_do_erp(v) -> str:
    return v.decode("latin-1") if isinstance(v, bytes) else str(v or "")


def _so_digitos(v) -> str:
    return "".join(c for c in _texto_do_erp(v) if c.isdigit())


def _observacao(v) -> str | None:
    """Um campo de observação do ERP (texto longo): as quebras de linha do Windows viram \\n, os espaços repetidos viram
    um, linhas vazias em sequência viram uma; vazio vira nulo."""
    if v is None:
        return None
    if hasattr(v, "read"):  # texto longo que o fdb entregou em partes
        v = v.read()
    if isinstance(v, bytes):
        v = v.decode("cp1252", "replace")
    linhas = []
    for linha in str(v).replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        linha = " ".join(linha.split())
        if linha or (linhas and linhas[-1]):
            linhas.append(linha)
    return "\n".join(linhas).strip()[:MAX_OBSERVACAO] or None


def _colunas(colunas: str) -> list[str]:
    return [c.split()[0] for c in colunas.split(", ")]


def _tabela_diferente(con: duckdb.DuckDBPyConnection, tabelas: dict[str, str] = TABELAS,
                      faltar_pode: bool = False) -> str | None:
    """A primeira tabela de `tabelas` que falta no cache ou tem outras colunas (None = formato atual).
    Com faltar_pode, só as que existem com outras colunas contam."""
    existentes = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
    for nome, colunas in tabelas.items():
        if nome not in existentes:
            if faltar_pode:
                continue
            return nome
        if [r[0] for r in con.execute(f"DESCRIBE {nome}").fetchall()] != _colunas(colunas):
            return nome
    return None


class Cache:
    def __init__(self, ini: configparser.ConfigParser, raiz: Path):
        self.ini = ini
        # "dados\cache.duckdb" no config: a barra invertida do Windows viraria parte do nome no Linux (VPS).
        self.arquivo = raiz / ini.get("cache", "arquivo", fallback="dados/cache.duckdb").replace("\\", "/")
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self.inicio = dt.date.fromisoformat(ini.get("cache", "inicio", fallback="2024-01-01"))
        self.banco = Path(ini.get("banco", "arquivo"))
        self._con: duckdb.DuckDBPyConnection | None = None
        self._trava = threading.RLock()
        self._trava_extracao = threading.Lock()
        self.estado = {"atualizando": False, "etapa": None, "erro": None, "inicio": None, "duracao": None}
        self.info: dict[str, str] = {}
        self.antigo = False  # cache de uma versão anterior do painel (falta tabela): precisa extrair de novo
        self.sem_detalhe = False  # falta o detalhe por cliente do Assistente (Metas e Projeções funcionam)
        self.sem_pedidos = False  # faltam os pedidos de venda (só a efetividade das campanhas precisa)
        self.sem_pedidos_detalhe = False  # faltam os pedidos um a um e os itens deles
        self.sem_rede = False  # falta a rede (frequência) dos clientes: a efetividade conta todos como semanais
        self.sem_credito = False  # faltam os títulos a receber e os limites (só a Reavaliação de Crédito precisa)
        self.sem_parcelas = False  # faltam as parcelas dos títulos: o crédito conta tudo como não pago
        self.sem_carteira = False  # falta o histórico da carteira (só a cobertura da positivação precisa)
        self.sem_brindes = False  # faltam os brindes: a premiação dos supervisores conta sem eles
        self.sem_comissao = False  # falta a comissão das vendas e os percentuais (só a aba Comissão precisa)
        self.sem_comissao_promotores = False  # falta a comissão de promotor: a aba Comissão mostra só a das vendas
        self.sem_devolucoes_notas = False  # faltam as devoluções nota a nota: a página Devoluções conta por cliente e dia
        self.sem_bloqueio = False  # falta o bloqueio dos clientes no ERP (só a Reavaliação de Crédito mostra)
        self.sem_cnpj = False  # falta o CNPJ dos clientes: a análise de um cadastro novo não liga ao cliente
        self.sem_parcelas_detalhe = False  # faltam as parcelas uma a uma: a página Inadimplência conta por título
        self.sem_prazos = False  # faltam os números dos prazos: a página de crédito não oferece a gravação no ERP
        self.sem_funcionarios = False  # faltam os funcionários e os setores do ERP: a troca de setor fica só no BI
        # O registro da carteira na extração (bi/carteira.py Carteira, que o painel do PC entrega depois de criar o
        # banco): (ativos, cadastro, data, tabelas do cache anterior) -> as tabelas para o cache novo. None: leva as do
        # cache anterior.
        self.carteira = None
        # O coletor (bi/coletor.py) lê o banco de produção, em uso, e não uma cópia: os dados são da hora da leitura (a
        # data do arquivo .GDB muda o tempo todo, e de outra máquina nem dá para ver).
        self.ao_vivo = False
        if self.arquivo.exists():
            try:
                self._abrir()
            except Exception as e:  # cache corrompido: será recriado
                log.warning("cache ilegível (%s); será recriado", e)
                self._con = None

    # --- leitura -------------------------------------------------------------------------
    def pronto(self) -> bool:
        return self._con is not None

    def consulta(self, sql: str, params: list | tuple = ()) -> list[tuple]:
        with self._trava:
            if self._con is None:
                raise RuntimeError("os dados ainda estão sendo preparados")
            return self._con.execute(sql, list(params)).fetchall()

    def df(self, sql: str, params: list | tuple = ()) -> pd.DataFrame:
        """Como consulta(), mas em DataFrame (para copiar muitas linhas de uma vez)."""
        with self._trava:
            if self._con is None:
                raise RuntimeError("os dados ainda estão sendo preparados")
            return self._con.execute(sql, list(params)).df()

    def em_partes(self, sql: str, params: list | tuple = (), linhas: int = 100_000):
        """Como df(), mas em partes de até ~`linhas` linhas, uma de cada vez (para copiar uma tabela grande sem juntar
        tudo na memória do Python). O cache fica travado até a última parte: use num laço até o fim."""
        with self._trava:
            if self._con is None:
                raise RuntimeError("os dados ainda estão sendo preparados")
            resultado = self._con.execute(sql, list(params))
            vetores = max(1, linhas // 2048)  # o DuckDB entrega em vetores de 2.048 linhas
            while True:
                parte = resultado.fetch_df_chunk(vetores)
                if not len(parte):
                    return
                yield parte

    def _abrir(self) -> None:
        con = duckdb.connect(str(self.arquivo), read_only=True)
        info = dict(con.execute("SELECT chave, valor FROM info").fetchall())
        antigo = _tabela_diferente(con) is not None
        sem_detalhe = _tabela_diferente(con, TABELAS_DETALHE) is not None
        sem_pedidos = _tabela_diferente(con, TABELAS_PEDIDOS) is not None
        sem_pedidos_detalhe = _tabela_diferente(con, TABELAS_PEDIDOS_DETALHE) is not None
        sem_rede = _tabela_diferente(con, TABELAS_REDE) is not None
        sem_credito = _tabela_diferente(con, TABELAS_CREDITO) is not None
        sem_parcelas = _tabela_diferente(con, TABELAS_PARCELAS) is not None
        sem_carteira = _tabela_diferente(con, TABELAS_CARTEIRA) is not None
        sem_brindes = _tabela_diferente(con, TABELAS_BRINDES) is not None
        sem_comissao = _tabela_diferente(con, TABELAS_COMISSAO) is not None
        sem_comissao_promotores = _tabela_diferente(con, TABELAS_COMISSAO_PROMOTORES) is not None
        sem_devolucoes_notas = _tabela_diferente(con, TABELAS_DEVOLUCOES_NOTAS) is not None
        sem_bloqueio = _tabela_diferente(con, TABELAS_BLOQUEIOS) is not None
        sem_cnpj = _tabela_diferente(con, TABELAS_CNPJ) is not None
        sem_parcelas_detalhe = _tabela_diferente(con, TABELAS_PARCELAS_DETALHE) is not None
        sem_prazos = _tabela_diferente(con, TABELAS_PRAZOS) is not None
        sem_funcionarios = _tabela_diferente(con, TABELAS_FUNCIONARIOS) is not None
        with self._trava:
            if self._con is not None:
                self._con.close()
            self._con = con
            self.info = info
            self.antigo = antigo
            self.sem_detalhe = sem_detalhe
            self.sem_pedidos = sem_pedidos
            self.sem_pedidos_detalhe = sem_pedidos_detalhe
            self.sem_rede = sem_rede
            self.sem_credito = sem_credito
            self.sem_parcelas = sem_parcelas
            self.sem_carteira = sem_carteira
            self.sem_brindes = sem_brindes
            self.sem_comissao = sem_comissao
            self.sem_comissao_promotores = sem_comissao_promotores
            self.sem_devolucoes_notas = sem_devolucoes_notas
            self.sem_bloqueio = sem_bloqueio
            self.sem_cnpj = sem_cnpj
            self.sem_parcelas_detalhe = sem_parcelas_detalhe
            self.sem_prazos = sem_prazos
            self.sem_funcionarios = sem_funcionarios

    def data_ref(self) -> dt.date | None:
        v = self.info.get("data_ref")
        return dt.date.fromisoformat(v) if v else None

    def dia_da_copia(self) -> dt.date:
        """O dia da cópia do banco do ERP de onde vieram os dados (sem ela, o da extração; sem nenhum, hoje)."""
        v = self.info.get("banco_copia") or self.info.get("extraido_em")
        return dt.datetime.fromisoformat(v).date() if v else dt.date.today()

    def conteudo(self) -> bytes:
        """O arquivo do cache inteiro (para enviar ao VPS), lido sem deixar uma troca acontecer no meio."""
        with self._trava:
            return self.arquivo.read_bytes()

    @staticmethod
    def conferir(arquivo: Path) -> dict[str, str]:
        """Abre um cache vindo de fora e confere se tem todas as tabelas; devolve a tabela info. O detalhe por
        cliente, os pedidos (resumo e um a um), a rede, o crédito, a carteira, os brindes, a comissão (das vendas e de
        promotor), as devoluções nota a nota, o bloqueio, o CNPJ dos clientes, as parcelas uma a uma e os números dos
        prazos podem faltar (pacote do PC ou do coletor com o código anterior), mas, se vierem, têm de estar no formato
        atual."""
        con = duckdb.connect(str(arquivo), read_only=True)
        try:
            nome = (_tabela_diferente(con) or _tabela_diferente(con, TABELAS_DETALHE, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_PEDIDOS, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_PEDIDOS_DETALHE, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_REDE, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_CREDITO, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_PARCELAS, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_CARTEIRA, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_BRINDES, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_COMISSAO, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_COMISSAO_PROMOTORES, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_DEVOLUCOES_NOTAS, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_BLOQUEIOS, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_CNPJ, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_PARCELAS_DETALHE, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_PRAZOS, faltar_pode=True)
                    or _tabela_diferente(con, TABELAS_FUNCIONARIOS, faltar_pode=True))
            if nome:
                raise ValueError(f"a tabela {nome} do cache recebido não tem as colunas esperadas")
            info = dict(con.execute("SELECT chave, valor FROM info").fetchall())
        finally:
            con.close()
        if not info.get("data_ref") or not info.get("extraido_em"):
            raise ValueError("o cache recebido não diz de quando são os dados")
        return info

    def trocar(self, novo: Path) -> None:
        """Põe `novo` no lugar do cache em uso. As consultas esperam a troca terminar."""
        with self._trava:
            if self._con is not None:
                self._con.close()
                self._con = None
            os.replace(novo, self.arquivo)
            self._abrir()

    def desatualizado(self) -> bool:
        """True se a cópia do banco é mais nova que a usada no cache, ou se o cache é de uma versão anterior. Pedidos,
        redes, crédito, parcelas, a carteira, os brindes, a comissão (das vendas e de promotor), as notas de devolução, o
        bloqueio, o CNPJ, as parcelas uma a uma ou os números dos prazos que não deu para ler ou registrar (pedidos_erro,
        pedidos_detalhe_erro, rede_erro, credito_erro, parcelas_erro, carteira_erro, brindes_erro, comissao_erro,
        comissao_promotores_erro, devolucoes_notas_erro, bloqueio_erro, cnpj_erro, parcelas_detalhe_erro, prazos_erro,
        funcionarios_erro)
        esperam a próxima cópia, em vez de extrair tudo de novo a cada minuto."""
        try:
            mtime = self.banco.stat().st_mtime
        except OSError:
            return False
        return (self._con is None or self.antigo or self.sem_detalhe
                or (self.sem_pedidos and not self.info.get("pedidos_erro"))
                or (self.sem_pedidos_detalhe and not self.info.get("pedidos_detalhe_erro"))
                or (self.sem_rede and not self.info.get("rede_erro"))
                or (self.sem_credito and not self.info.get("credito_erro"))
                or (self.sem_parcelas and not self.info.get("parcelas_erro"))
                or (self.sem_carteira and not self.info.get("carteira_erro"))
                or (self.sem_brindes and not self.info.get("brindes_erro"))
                or (self.sem_comissao and not self.info.get("comissao_erro"))
                or (self.sem_comissao_promotores and not self.info.get("comissao_promotores_erro"))
                or (self.sem_devolucoes_notas and not self.info.get("devolucoes_notas_erro"))
                or (self.sem_bloqueio and not self.info.get("bloqueio_erro"))
                or (self.sem_cnpj and not self.info.get("cnpj_erro"))
                or (self.sem_parcelas_detalhe and not self.info.get("parcelas_detalhe_erro"))
                or (self.sem_prazos and not self.info.get("prazos_erro"))
                or (self.sem_funcionarios and not self.info.get("funcionarios_erro"))
                or float(self.info.get("banco_mtime", 0)) < mtime - 1)

    # --- extração ------------------------------------------------------------------------
    def atualizar_em_segundo_plano(self) -> bool:
        if self.estado["atualizando"]:
            return False
        threading.Thread(target=self.atualizar, name="extracao", daemon=True).start()
        return True

    def atualizar(self) -> None:
        if not self._trava_extracao.acquire(blocking=False):
            return
        t0 = time.time()
        self.estado.update(atualizando=True, etapa="Conectando ao banco", erro=None, inicio=dt.datetime.now().isoformat(timespec="seconds"))
        novo = self.arquivo.with_name(self.arquivo.stem + ".novo.duckdb")
        restos = (novo, novo.with_name(novo.name + ".wal"))  # o que sobra de uma extração interrompida à força
        con = None
        try:
            for resto in restos:
                resto.unlink(missing_ok=True)
            con = duckdb.connect(str(novo))
            # Cada tabela vai para o cache novo assim que é lida (veja NA_MEMORIA), e não todas juntas no fim.
            dados = self._extrair(_Dados(lambda nome, linhas: self._gravar(con, nome, linhas)))
            self.estado["etapa"] = "Registrando a carteira"
            self._carteira(dados)
            self.estado["etapa"] = "Gravando cache local"
            # pedidos, rede, crédito, parcelas, carteira, brindes, comissão (das vendas e de promotor), notas de
            # devolução, bloqueio, CNPJ, parcelas uma a uma e números dos prazos: a leitura (ou o registro) pode ter
            # falhado
            opcionais = {k: v for k, v in {**TABELAS_PEDIDOS, **TABELAS_PEDIDOS_DETALHE, **TABELAS_REDE,
                                           **TABELAS_CREDITO, **TABELAS_PARCELAS, **TABELAS_CARTEIRA,
                                           **TABELAS_BRINDES, **TABELAS_COMISSAO, **TABELAS_COMISSAO_PROMOTORES,
                                           **TABELAS_DEVOLUCOES_NOTAS, **TABELAS_BLOQUEIOS, **TABELAS_CNPJ,
                                           **TABELAS_PARCELAS_DETALHE, **TABELAS_PRAZOS,
                                           **TABELAS_FUNCIONARIOS}.items()
                         if k in dados}
            pedidos = "pedidos_venda" in opcionais
            for nome in {**TABELAS, **TABELAS_DETALHE, **opcionais}:
                linhas = dados.pop(nome)
                if linhas is not GRAVADA:  # as que ficaram na memória até aqui
                    self._gravar(con, nome, linhas)
                del linhas
            con.execute("CREATE INDEX ix_vi ON vendas_itens (data)")
            con.execute("CREATE INDEX ix_vc ON vendas_clientes (data)")
            con.execute("CREATE INDEX ix_di ON devolucoes_itens (data)")
            con.execute("CREATE INDEX ix_vci ON vendas_clientes_itens (data)")
            con.execute("CREATE INDEX ix_dci ON devolucoes_clientes_itens (data)")
            if pedidos:
                con.execute("CREATE INDEX ix_pv ON pedidos_venda (data)")
            if "titulos_receber" in opcionais:
                con.execute("CREATE INDEX ix_tr ON titulos_receber (id_cliente)")
            if "titulos_parcelas" in opcionais:
                con.execute("CREATE INDEX ix_tp ON titulos_parcelas (id)")
            if "brindes_clientes_itens" in opcionais:
                con.execute("CREATE INDEX ix_bci ON brindes_clientes_itens (data)")
            if "comissoes_vendas" in opcionais:
                con.execute("CREATE INDEX ix_cv ON comissoes_vendas (data)")
            if "comissoes_promotores" in opcionais:
                con.execute("CREATE INDEX ix_cp ON comissoes_promotores (data)")
            self._conferir_detalhe(con)
            con.close()
            con = None
            self.trocar(novo)
            self.estado["duracao"] = round(time.time() - t0, 1)
            log.info("cache atualizado em %.1f s (dados até %s)", time.time() - t0, self.info.get("data_ref"))
        except (Exception, _FalhaAoGravar) as e:
            if isinstance(e, SemSenhaDoBanco):
                log.warning("%s", e)
            else:
                log.exception("falha ao atualizar o cache")
            self.estado["erro"] = str(e)
            if self._con is None and self.arquivo.exists():
                try:
                    self._abrir()
                except Exception:
                    pass
        finally:
            if con is not None:  # a extração parou no meio: o cache novo, pela metade, não fica na pasta
                try:
                    con.close()
                    for resto in restos:
                        resto.unlink(missing_ok=True)
                except Exception:
                    pass
            self.estado.update(atualizando=False, etapa=None)
            self._trava_extracao.release()

    @staticmethod
    def _gravar(con: duckdb.DuckDBPyConnection, nome: str, linhas: list) -> None:
        """Cria a tabela `nome` no cache novo, com as linhas (na ordem de ORDEM, para as que têm)."""
        colunas = TODAS[nome]
        con.execute(f"CREATE TABLE {nome} ({colunas})")
        if linhas:
            df = pd.DataFrame(linhas, columns=_colunas(colunas))
            del linhas
            con.register("df_tmp", df)
            ordem = f" ORDER BY {ORDEM[nome]}" if nome in ORDEM else ""
            con.execute(f"INSERT INTO {nome} SELECT * FROM df_tmp{ordem}")
            con.unregister("df_tmp")
            del df

    def _carteira_anterior(self) -> dict[str, list] | None:
        """As tabelas da carteira do cache em uso (None se ele não tem)."""
        if self._con is None or self.sem_carteira:
            return None
        try:
            return {nome: self.consulta(f"SELECT {', '.join(_colunas(colunas))} FROM {nome}")
                    for nome, colunas in TABELAS_CARTEIRA.items()}
        except Exception as e:  # o cache mudou no meio: a carteira fica para a próxima
            log.warning("não deu para ler a carteira do cache em uso: %s", e)
            return None

    def _carteira(self, dados: dict[str, list]) -> None:
        """Registra a carteira do dia da cópia (bi/carteira.py) e põe as tabelas dela nos dados do cache novo. Sem o
        banco (fora do ar ou sem o registro), leva as do cache em uso e marca carteira_erro: a extração e o envio ao
        VPS não dependem do banco."""
        from .carteira import estado

        anterior = self._carteira_anterior()
        try:
            if self.carteira is None:
                raise RuntimeError("o registro da carteira não foi ligado ao banco de dados")
            ativos, cadastro = estado(dados["clientes"], dados["clientes_detalhes"])
            data = dt.date.fromisoformat(dict(dados["info"])["banco_copia"][:10])
            dados.update(self.carteira(ativos, cadastro, data, anterior))
        except Exception as e:
            log.warning("não deu para registrar a carteira (o cache leva a do anterior): %s", e)
            dados["info"].append(("carteira_erro", str(e)[:300]))
            if anterior:
                dados.update(anterior)

    @staticmethod
    def _conferir_detalhe(con: duckdb.DuckDBPyConnection) -> None:
        """O detalhe por cliente (e as devoluções nota a nota) agrupam as mesmas linhas do ERP de outro jeito: os totais
        têm de bater."""
        pares = [("vendas_clientes_itens", "vendas_itens"), ("devolucoes_clientes_itens", "devolucoes_itens")]
        if con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'devolucoes_notas'").fetchone()[0]:
            pares.append(("devolucoes_notas", "devolucoes_itens"))
        for detalhe, base in pares:
            a, b = (con.execute(f"SELECT COALESCE(SUM(valor), 0) FROM {t}").fetchone()[0] for t in (detalhe, base))
            if abs(a - b) > 1:
                log.warning("o total de %s (%.2f) não bate com o de %s (%.2f)", detalhe, a, base, b)

    def _extrair(self, dados: dict[str, list] | None = None) -> dict[str, list]:
        """Lê o ERP e põe as linhas de cada tabela em `dados` (o de atualizar() grava cada uma no cache novo na hora)."""
        from .fb import BancoSomenteLeitura  # só aqui: o VPS não tem Firebird (nem Windows)

        b = self.ini["banco"]
        if b.get("senha", SENHA_EXEMPLO) in ("", SENHA_EXEMPLO):
            raise SemSenhaDoBanco("falta a senha do banco: copie config.exemplo.ini para config.ini e "
                                  "preencha a senha em [banco]")
        hoje = dt.date.today()
        de = dt.datetime.combine(self.inicio, dt.time())
        ate = dt.datetime.combine(hoje + dt.timedelta(days=1), dt.time())  # descarta datas digitadas erradas no futuro
        # Quando a cópia chegou (antes do Firebird mexer no arquivo); ao vivo, a hora em que a leitura começa.
        copia_mtime = time.time() if self.ao_vivo else self.banco.stat().st_mtime
        dados = {} if dados is None else dados
        with BancoSomenteLeitura(b["arquivo"], b["usuario"], b["senha"], b.get("host", "localhost"),
                                 b.get("fbclient"), b.get("codificacao", "cp1252"),
                                 isolamento=b.get("isolamento", "snapshot").strip().lower()) as bd:
            self.estado["etapa"] = "Lendo itens vendidos"
            dados["vendas_itens"] = [
                (_data(d), v, p, float(val or 0), float(q or 0)) for d, v, p, val, q in bd.consulta(
                    "SELECT v.DATA, COALESCE(v.ID_VENDEDOR, 0), COALESCE(l.ID_ITEM, 0), "
                    "SUM(l.VALORTOTALITEM), SUM(l.QUANTIDADE) "
                    "FROM VENDAS v JOIN LISTAVENDA l ON l.ID_VENDA = v.ID_VENDA "
                    "WHERE v.DATA >= ? AND v.DATA < ? AND v.DATACANCELAMENTO IS NULL "
                    "GROUP BY 1, 2, 3", (de, ate))]
            self.estado["etapa"] = "Lendo clientes atendidos"
            dados["vendas_clientes"] = [
                (_data(d), v, c, t, n) for d, v, c, t, n in bd.consulta(
                    "SELECT v.DATA, COALESCE(v.ID_VENDEDOR, 0), v.ID_CLIENTE, MAX(v.TIPOCLIENTE), COUNT(*) "
                    "FROM VENDAS v WHERE v.DATA >= ? AND v.DATA < ? AND v.DATACANCELAMENTO IS NULL "
                    "GROUP BY 1, 2, 3", (de, ate))]
            self.estado["etapa"] = "Lendo vendas por cliente"
            dados["vendas_clientes_mes"] = [
                (dt.date(int(a), int(m), 1), c, t, p, float(val or 0)) for a, m, c, t, p, val in bd.consulta(
                    "SELECT EXTRACT(YEAR FROM v.DATA), EXTRACT(MONTH FROM v.DATA), v.ID_CLIENTE, v.TIPOCLIENTE, "
                    "COALESCE(l.ID_ITEM, 0), SUM(l.VALORTOTALITEM) "
                    "FROM VENDAS v JOIN LISTAVENDA l ON l.ID_VENDA = v.ID_VENDA "
                    "WHERE v.DATA >= ? AND v.DATA < ? AND v.DATACANCELAMENTO IS NULL "
                    "GROUP BY 1, 2, 3, 4, 5", (de, ate))]
            self.estado["etapa"] = "Lendo devoluções"
            dados["devolucoes_itens"] = [
                (_data(d), v, p, m, bool(c), float(val or 0), float(q or 0)) for d, v, p, m, c, val, q in bd.consulta(
                    "SELECT CAST(d.ENTRADA AS DATE), COALESCE(d.ID_VENDEDOR, 0), COALESCE(l.ID_ITEM, 0), "
                    "COALESCE(l.ID_MOTIVODEVOLUCAO, 0), "
                    "CASE WHEN d.DATACANCELAMENTO IS NULL THEN 0 ELSE 1 END, "
                    "SUM(l.VALORTOTALITEM), SUM(l.QUANTIDADE) "
                    "FROM DEVOLUCOESVENDA d JOIN LISTADEVOLUCAOVENDA l ON l.ID_DEVOLUCAO = d.ID_DEVOLUCAO "
                    "WHERE d.ENTRADA >= ? AND d.ENTRADA < ? GROUP BY 1, 2, 3, 4, 5", (de, ate))]
            self.estado["etapa"] = "Lendo vendas por cliente e dia"
            dados["vendas_clientes_itens"] = [
                (_data(d), v, c, t, p, float(val or 0), float(q or 0)) for d, v, c, t, p, val, q in bd.consulta(
                    "SELECT CAST(v.DATA AS DATE), COALESCE(v.ID_VENDEDOR, 0), v.ID_CLIENTE, v.TIPOCLIENTE, "
                    "COALESCE(l.ID_ITEM, 0), SUM(l.VALORTOTALITEM), SUM(l.QUANTIDADE) "
                    "FROM VENDAS v JOIN LISTAVENDA l ON l.ID_VENDA = v.ID_VENDA "
                    "WHERE v.DATA >= ? AND v.DATA < ? AND v.DATACANCELAMENTO IS NULL "
                    "GROUP BY 1, 2, 3, 4, 5", (de, ate))]
            self.estado["etapa"] = "Lendo devoluções por cliente"
            dados["devolucoes_clientes_itens"] = [
                (_data(d), v, c, t, p, m, bool(cc), float(val or 0), float(q or 0))
                for d, v, c, t, p, m, cc, val, q in bd.consulta(
                    "SELECT CAST(d.ENTRADA AS DATE), COALESCE(d.ID_VENDEDOR, 0), d.ID_CLIENTE, d.TIPOCLIENTE, "
                    "COALESCE(l.ID_ITEM, 0), COALESCE(l.ID_MOTIVODEVOLUCAO, 0), "
                    "CASE WHEN d.DATACANCELAMENTO IS NULL THEN 0 ELSE 1 END, "
                    "SUM(l.VALORTOTALITEM), SUM(l.QUANTIDADE) "
                    "FROM DEVOLUCOESVENDA d JOIN LISTADEVOLUCAOVENDA l ON l.ID_DEVOLUCAO = d.ID_DEVOLUCAO "
                    "WHERE d.ENTRADA >= ? AND d.ENTRADA < ? GROUP BY 1, 2, 3, 4, 5, 6, 7", (de, ate))]
            self.estado["etapa"] = "Lendo cadastros"
            dados["clientes_detalhes"] = [
                (i, rs, cid, uf, ar, nar, sg, nsg, int(ina or 0), _data(dc))
                for i, rs, cid, uf, ar, nar, sg, nsg, ina, dc in bd.consulta(
                    "SELECT c.ID_CLIENTE, c.RAZAOSOCIAL, c.CIDADE, c.ESTADO, c.ID_AREA, a.NOME, c.ID_SEGMENTO, s.NOME, "
                    "c.INATIVO, c.DATACADASTRO FROM CLIENTES c "
                    "LEFT JOIN AREASCOMERCIAIS a ON a.ID_AREA = c.ID_AREA "
                    "LEFT JOIN SEGMENTO s ON s.ID_SEGMENTO = c.ID_SEGMENTO")]
            dados["produtos"] = bd.consulta(
                "SELECT p.ID_PRODUTO, p.NOME, p.ID_LINHA, l.NOME, p.UNIDADE, COALESCE(p.INATIVO, 0) "
                "FROM PRODUTOS p LEFT JOIN LINHASPRODUCAO l ON l.ID_LINHA = p.ID_LINHA")
            dados["vendedores"] = bd.consulta(
                "SELECT v.ID_VENDEDOR, v.NOME, v.ID_SUPERVISOR, s.NOME, COALESCE(v.INATIVO, 0) "
                "FROM VENDEDORES v LEFT JOIN SUPERVISOR s ON s.ID_SUPERVISOR = v.ID_SUPERVISOR")
            dados["clientes"] = bd.consulta("SELECT ID_CLIENTE, NOME, COALESCE(ID_VENDEDOR, 0) FROM CLIENTES")
            dados["motivos"] = bd.consulta("SELECT ID_MOTIVODEVOLUCAO, NOME FROM MOTIVODEVOLUCAO")
            # Por último e à parte: se a tabela de pedidos mudar no ERP, o resto do painel não para.
            self.estado["etapa"] = "Lendo pedidos de venda"
            pedidos_erro = None
            try:
                dados["pedidos_venda"] = [
                    (_data(d), v, c, t, tp, None if ca is None else int(ca), n, float(tot or 0))
                    for d, v, c, t, tp, ca, n, tot in bd.consulta(
                        "SELECT CAST(p.DATA AS DATE), COALESCE(p.ID_VENDEDOR, 0), p.ID_CLIENTE, p.TIPOCLIENTE, "
                        "p.TIPOPEDIDO, p.CANCELADA, COUNT(*), SUM(p.TOTAL) FROM PEDIDOVENDAS p "
                        "WHERE p.DATA >= ? AND p.DATA < ? GROUP BY 1, 2, 3, 4, 5, 6", (de, ate))]
            except Exception as e:
                log.warning("não deu para ler os pedidos de venda (a efetividade das campanhas fica sem dados): %s", e)
                pedidos_erro = str(e)[:300]
            # Os pedidos um a um e os itens deles, também à parte (as duas tabelas vêm juntas ou nenhuma).
            self.estado["etapa"] = "Lendo os pedidos um a um"
            pedidos_detalhe_erro = None
            try:
                ate_pedidos = dt.datetime.combine(hoje + dt.timedelta(days=DIAS_PEDIDOS_FUTUROS + 1), dt.time())
                nomes_status = {**STATUS_FORA_DO_ERP, **dict(bd.consulta("SELECT CODIGO, NOME FROM STATUSPEDIDO"))}
                cabecalhos = [
                    (i, _data(d), cr, _data(en), c, t, v, tp, st, nomes_status.get(st), bool(ca), o,
                     None if tp == "PEDIDOBRINDE" else iv, iv if tp == "PEDIDOBRINDE" else None, nf or None,
                     float(tot or 0), float(dsc or 0), float(pl or 0))
                    for i, d, cr, en, c, t, v, tp, st, ca, o, iv, nf, tot, dsc, pl in bd.consulta(
                        "SELECT p.ID_PEDIDOVENDA, CAST(p.DATA AS DATE), p.DATACADASTRO, CAST(p.DATAENTREGA AS DATE), "
                        "p.ID_CLIENTE, p.TIPOCLIENTE, COALESCE(p.ID_VENDEDOR, 0), p.TIPOPEDIDO, p.STATUS, "
                        "COALESCE(p.CANCELADA, 0), p.ORIGEM, p.ID_VENDA, COALESCE(v.NOTAFISCAL, x.NOTAFISCAL), "
                        "p.TOTAL, p.TOTALDESCONTO, p.PESOLIQUIDO FROM PEDIDOVENDAS p "
                        "LEFT JOIN VENDAS v ON v.ID_VENDA = p.ID_VENDA AND p.TIPOPEDIDO <> 'PEDIDOBRINDE' "
                        "LEFT JOIN BRINDES x ON x.ID_BRINDE = p.ID_VENDA AND p.TIPOPEDIDO = 'PEDIDOBRINDE' "
                        "WHERE p.DATA >= ? AND p.DATA < ?", (de, ate_pedidos))]
                itens = [
                    (i, p, float(q or 0), float(pr or 0), float(pt or 0), float(dsc or 0), float(tot or 0))
                    for i, p, q, pr, pt, dsc, tot in bd.consulta(
                        "SELECT l.ID_PEDIDOVENDA, COALESCE(l.ID_ITEM, 0), l.QUANTIDADE, l.PRECO, l.PRECOTABELA, "
                        "l.VALORDESCONTO, l.VALORTOTALITEM FROM LISTAPEDIDOVENDA l "
                        "JOIN PEDIDOVENDAS p ON p.ID_PEDIDOVENDA = l.ID_PEDIDOVENDA "
                        "WHERE p.DATA >= ? AND p.DATA < ?", (de, ate_pedidos))]
                dados["pedidos_venda_detalhe"], dados["pedidos_venda_itens"] = cabecalhos, itens
                del cabecalhos, itens  # já estão no cache novo: solta as listas (os itens têm ~1 milhão de linhas)
            except Exception as e:
                log.warning("não deu para ler os pedidos um a um: %s", e)
                pedidos_detalhe_erro = str(e)[:300]
            # A rede de cada cliente (frequência de compra da efetividade), também à parte.
            self.estado["etapa"] = "Lendo as redes dos clientes"
            rede_erro = None
            try:
                dados["clientes_rede"] = bd.consulta(
                    "SELECT c.ID_CLIENTE, r.NOME FROM CLIENTES c JOIN REDES r ON r.ID_REDE = c.ID_REDE")
            except Exception as e:
                log.warning("não deu para ler as redes dos clientes (a efetividade conta todos como semanais): %s", e)
                rede_erro = str(e)[:300]
            # Títulos a receber e limites (Reavaliação de Crédito), também à parte. Todo o histórico, como no Power
            # BI; a data de emissão vem com hora zero, e as datas digitadas erradas (ano 7190) ficam como estão.
            self.estado["etapa"] = "Lendo os títulos a receber"
            credito_erro = None
            try:
                titulos = [
                    (i, c, v, _data(e), _data(ve), _data(q), int(qt or 0), float(t or 0))
                    for i, c, v, e, ve, q, qt, t in bd.consulta(
                        "SELECT ID_CONTARECEBER, ID_CLIENTE, COALESCE(ID_VENDEDOR, 0), CAST(DATAEMISSAO AS DATE), "
                        "CAST(VENCIMENTO AS DATE), CAST(DATAQUITACAO AS DATE), QUITADO, TOTAL FROM CONTASRECEBER "
                        "WHERE DATACANCELAMENTO IS NULL AND TIPOCLIENTE = 'CLIENTE' AND ORIGEM = 'VENDA'")]
                limites = [(i, float(lim or 0), p) for i, lim, p in bd.consulta(
                    "SELECT c.ID_CLIENTE, c.LIMITECREDITO, o.NOME FROM CLIENTES c "
                    "LEFT JOIN OPCAOPAGAMENTO o ON o.ID_OPCAO = c.ID_OPCAOPAGAMENTO")]
                dados["titulos_receber"], dados["clientes_credito"] = titulos, limites
                del titulos, limites
            except Exception as e:
                log.warning("não deu para ler os títulos a receber (a Reavaliação de Crédito fica sem dados): %s", e)
                credito_erro = str(e)[:300]
            # As parcelas dos mesmos títulos (boleto dividido em 7, 14, 21 dias...), também à parte.
            self.estado["etapa"] = "Lendo as parcelas dos títulos"
            parcelas_erro = None
            try:
                dados["titulos_parcelas"] = [
                    (i, int(n or 0), int(pg or 0), float(v or 0)) for i, n, pg, v in bd.consulta(
                        "SELECT p.ID_CONTARECEBER, COUNT(*), SUM(CASE WHEN p.QUITADO = 1 THEN 1 ELSE 0 END), "
                        "SUM(CASE WHEN p.QUITADO = 1 THEN p.VALORRECEBER "
                        "WHEN COALESCE(p.VALORRECEBIDO, 0) < p.VALORRECEBER THEN COALESCE(p.VALORRECEBIDO, 0) "
                        "ELSE p.VALORRECEBER END) "
                        "FROM PARCELASCONTASRECEBER p JOIN CONTASRECEBER c ON c.ID_CONTARECEBER = p.ID_CONTARECEBER "
                        "WHERE c.DATACANCELAMENTO IS NULL AND c.TIPOCLIENTE = 'CLIENTE' AND c.ORIGEM = 'VENDA' "
                        "GROUP BY p.ID_CONTARECEBER")]
            except Exception as e:
                log.warning("não deu para ler as parcelas dos títulos (o crédito conta tudo como não pago): %s", e)
                parcelas_erro = str(e)[:300]
            # As parcelas uma a uma e, por título, a venda, a nota e o prazo (página Inadimplência), também à parte: as
            # duas vêm juntas ou nenhuma. A quitação e o vencimento anterior com o "zero" do ERP viram nulo; o prazo
            # repete poucos nomes, então todos os títulos apontam para o mesmo texto.
            self.estado["etapa"] = "Lendo as parcelas uma a uma"
            parcelas_detalhe_erro = None
            try:
                parcelas = [
                    (i, t, int(n or 0), _data(ve), _data_erp(va), _data_erp(q), int(qt or 0), int(qp or 0),
                     float(v or 0), float(r or 0), float(j or 0), float(a or 0))
                    for i, t, n, ve, va, q, qt, qp, v, r, j, a in bd.consulta(
                        "SELECT p.ID_PARCELA, p.ID_CONTARECEBER, p.NUMEROPARCELA, CAST(p.VENCIMENTO AS DATE), "
                        "CAST(p.VENCIMENTOANTERIOR AS DATE), CAST(p.DATAQUITACAO AS DATE), p.QUITADO, p.QUITADOPARCIAL, "
                        "p.VALORRECEBER, p.VALORRECEBIDO, p.JUROS, p.ABATIMENTO "
                        "FROM PARCELASCONTASRECEBER p JOIN CONTASRECEBER c ON c.ID_CONTARECEBER = p.ID_CONTARECEBER "
                        "WHERE c.DATACANCELAMENTO IS NULL AND c.TIPOCLIENTE = 'CLIENTE' AND c.ORIGEM = 'VENDA'")]
                prazos: dict[str, str] = {}
                detalhes = []
                for i, venda, nota, prazo in bd.consulta(
                        "SELECT c.ID_CONTARECEBER, c.ID_VENDA, c.NUMERONOTA, o.NOME FROM CONTASRECEBER c "
                        "LEFT JOIN OPCAOPAGAMENTO o ON o.ID_OPCAO = c.ID_OPCAOPAGAMENTO "
                        "WHERE c.DATACANCELAMENTO IS NULL AND c.TIPOCLIENTE = 'CLIENTE' AND c.ORIGEM = 'VENDA'"):
                    prazo = " ".join(str(prazo or "").split()) or None
                    detalhes.append((i, venda, (str(nota).strip() or None) if nota is not None else None,
                                     prazos.setdefault(prazo, prazo) if prazo else None))
                dados["parcelas_receber"], dados["titulos_detalhes"] = parcelas, detalhes
                del parcelas, detalhes
            except Exception as e:
                log.warning("não deu para ler as parcelas uma a uma (a página Inadimplência conta por título): %s", e)
                parcelas_detalhe_erro = str(e)[:300]
            # Os brindes (premiação dos supervisores), também à parte. Os sem cliente (transferências, consumo
            # interno) não entram em nenhuma carteira.
            self.estado["etapa"] = "Lendo os brindes"
            brindes_erro = None
            try:
                dados["brindes_clientes_itens"] = [
                    (_data(d), v, c, t, p, m, float(val or 0), float(q or 0))
                    for d, v, c, t, p, m, val, q in bd.consulta(
                        "SELECT CAST(b.DATA AS DATE), COALESCE(b.ID_VENDEDOR, 0), b.ID_CLIENTE, b.TIPOCLIENTE, "
                        "COALESCE(l.ID_ITEM, 0), COALESCE(b.ID_MOTIVO, 0), SUM(l.VALORTOTALITEM), SUM(l.QUANTIDADE) "
                        "FROM BRINDES b JOIN LISTABRINDE l ON l.ID_BRINDE = b.ID_BRINDE "
                        "WHERE b.DATA >= ? AND b.DATA < ? AND b.DATACANCELAMENTO IS NULL AND b.ID_CLIENTE IS NOT NULL "
                        "GROUP BY 1, 2, 3, 4, 5, 6", (de, ate))]
            except Exception as e:
                log.warning("não deu para ler os brindes (a premiação dos supervisores conta sem eles): %s", e)
                brindes_erro = str(e)[:300]
            # A comissão das vendas (o valor que o ERP gravou em cada item) e a tabela de percentuais por vendedor e
            # produto, também à parte. As linhas de promotor (VENDEDOR = 0) e de supervisor (2) ficam fora.
            self.estado["etapa"] = "Lendo as comissões"
            comissao_erro = None
            try:
                vendas_comissao = [
                    (_data(d), v, t, p, float(val or 0), float(c or 0))
                    for d, v, t, p, val, c in bd.consulta(
                        "SELECT CAST(v.DATA AS DATE), COALESCE(v.ID_VENDEDOR, 0), v.TIPOCLIENTE, COALESCE(l.ID_ITEM, 0), "
                        "SUM(l.VALORTOTALITEM), SUM(COALESCE(l.VALORCOMISSAO, 0)) "
                        "FROM VENDAS v JOIN LISTAVENDA l ON l.ID_VENDA = v.ID_VENDA "
                        "WHERE v.DATA >= ? AND v.DATA < ? AND v.DATACANCELAMENTO IS NULL "
                        "GROUP BY 1, 2, 3, 4", (de, ate))]
                percentuais = [(v, p, float(c or 0)) for v, p, c in bd.consulta(
                    "SELECT ID_VENDEDOR, ID_PRODUTO, COMISSAO FROM CONFIGCOMISSAOVENDEDOR "
                    "WHERE VENDEDOR = 1 AND ID_VENDEDOR IS NOT NULL AND ID_PRODUTO IS NOT NULL")]
                dados["comissoes_vendas"], dados["comissoes_percentuais"] = vendas_comissao, percentuais
                del vendas_comissao, percentuais
            except Exception as e:
                log.warning("não deu para ler as comissões (a aba Comissão das Premiações fica sem dados): %s", e)
                comissao_erro = str(e)[:300]
            # A comissão de promotor (vendas, devoluções e brindes com promotor), a tabela de % dos promotores (VENDEDOR =
            # 0) e os nomes deles, também à parte: as três vêm juntas ou nenhuma. Só de cliente (a aba só usa essas) e só
            # dos promotores com comissão, com % na tabela ou algum valor gravado: o promotor que o ERP põe por padrão
            # nas vendas (0, sem comissão) sozinho teria ~140 mil linhas.
            self.estado["etapa"] = "Lendo a comissão dos promotores"
            comissao_promotores_erro = None
            try:
                percentuais_promotores = [(pr, p, float(c or 0)) for pr, p, c in bd.consulta(
                    "SELECT ID_PROMOTOR, ID_PRODUTO, COMISSAO FROM CONFIGCOMISSAOVENDEDOR "
                    "WHERE VENDEDOR = 0 AND ID_PROMOTOR IS NOT NULL AND ID_PRODUTO IS NOT NULL")]
                # A comissão é o valor do item × o % do promotor gravado nele, e não o VALORCOMISSAOPROMOTOR: o % vem
                # certo, mas o valor às vezes não (zero, ou 1/6 do certo; ~10 itens por mês), e o relatório de comissão
                # do ERP, que o RH paga, recalcula assim (out/26: Jamille R$ 999,45 e Michele R$ 998,83 no centavo).
                vendas = [
                    ("venda", _data(d), pr, v, t, p, None, False, float(val or 0), float(c or 0))
                    for d, pr, v, t, p, val, c in bd.consulta(
                        "SELECT CAST(v.DATA AS DATE), v.ID_PROMOTOR, COALESCE(v.ID_VENDEDOR, 0), v.TIPOCLIENTE, "
                        "COALESCE(l.ID_ITEM, 0), SUM(l.VALORTOTALITEM), "
                        "SUM(CAST(l.VALORTOTALITEM AS DOUBLE PRECISION) * COALESCE(l.COMISSAOPROMOTOR, 0)) / 100 "
                        "FROM VENDAS v JOIN LISTAVENDA l ON l.ID_VENDA = v.ID_VENDA "
                        "WHERE v.DATA >= ? AND v.DATA < ? AND v.DATACANCELAMENTO IS NULL AND v.ID_PROMOTOR IS NOT NULL "
                        "AND v.TIPOCLIENTE = 'CLIENTE' GROUP BY 1, 2, 3, 4, 5", (de, ate))]
                com_comissao = {x[0] for x in percentuais_promotores} | {x[2] for x in vendas if x[9]}
                linhas = [x for x in vendas if x[2] in com_comissao]
                del vendas
                linhas += [
                    ("devolucao", _data(d), pr, v, t, p, m, bool(cc), float(val or 0), float(c or 0))
                    for d, pr, v, t, p, m, cc, val, c in bd.consulta(
                        "SELECT CAST(d.ENTRADA AS DATE), d.ID_PROMOTOR, COALESCE(d.ID_VENDEDOR, 0), d.TIPOCLIENTE, "
                        "COALESCE(l.ID_ITEM, 0), COALESCE(l.ID_MOTIVODEVOLUCAO, 0), "
                        "CASE WHEN d.DATACANCELAMENTO IS NULL THEN 0 ELSE 1 END, "
                        "SUM(l.VALORTOTALITEM), "
                        "SUM(CAST(l.VALORTOTALITEM AS DOUBLE PRECISION) * COALESCE(l.COMISSAOPROMOTOR, 0)) / 100 "
                        "FROM DEVOLUCOESVENDA d JOIN LISTADEVOLUCAOVENDA l ON l.ID_DEVOLUCAO = d.ID_DEVOLUCAO "
                        "WHERE d.ENTRADA >= ? AND d.ENTRADA < ? AND d.ID_PROMOTOR IS NOT NULL AND d.TIPOCLIENTE = 'CLIENTE' "
                        "GROUP BY 1, 2, 3, 4, 5, 6, 7", (de, ate)) if pr in com_comissao]
                linhas += [
                    ("brinde", _data(d), pr, v, t, p, m, False, float(val or 0), 0.0)
                    for d, pr, v, t, p, m, val in bd.consulta(
                        "SELECT CAST(b.DATA AS DATE), b.ID_PROMOTOR, COALESCE(b.ID_VENDEDOR, 0), b.TIPOCLIENTE, "
                        "COALESCE(l.ID_ITEM, 0), COALESCE(b.ID_MOTIVO, 0), SUM(l.VALORTOTALITEM) "
                        "FROM BRINDES b JOIN LISTABRINDE l ON l.ID_BRINDE = b.ID_BRINDE "
                        "WHERE b.DATA >= ? AND b.DATA < ? AND b.DATACANCELAMENTO IS NULL AND b.ID_CLIENTE IS NOT NULL "
                        "AND b.ID_PROMOTOR IS NOT NULL AND b.TIPOCLIENTE = 'CLIENTE' GROUP BY 1, 2, 3, 4, 5, 6", (de, ate))
                    if pr in com_comissao]
                promotores = [(i, " ".join(str(n or "").split()) or None, int(ina or 0)) for i, n, ina in bd.consulta(
                    "SELECT ID_PROMOTOR, NOME, COALESCE(INATIVO, 0) FROM PROMOTORES")]
                dados.update(comissoes_promotores=linhas, comissoes_percentuais_promotores=percentuais_promotores,
                             promotores=promotores)
                del linhas, percentuais_promotores, promotores
            except Exception as e:
                log.warning("não deu para ler a comissão dos promotores (a aba Comissão fica só com a das vendas): %s", e)
                comissao_promotores_erro = str(e)[:300]
            # As devoluções nota a nota (página Devoluções), também à parte. O número e a série vazios viram nulo.
            self.estado["etapa"] = "Lendo as notas de devolução"
            devolucoes_notas_erro = None
            try:
                dados["devolucoes_notas"] = [
                    (i, (str(n).strip() or None) if n is not None else None,
                     (str(s).strip() or None) if s is not None else None, _data(em), _data(d), v, c, t, bool(cc), p, m,
                     float(val or 0), float(q or 0))
                    for i, n, s, em, d, v, c, t, cc, p, m, val, q in bd.consulta(
                        "SELECT d.ID_DEVOLUCAO, d.NUMDOCUMENTO, d.SERIE, CAST(d.DATA AS DATE), CAST(d.ENTRADA AS DATE), "
                        "COALESCE(d.ID_VENDEDOR, 0), d.ID_CLIENTE, d.TIPOCLIENTE, "
                        "CASE WHEN d.DATACANCELAMENTO IS NULL THEN 0 ELSE 1 END, COALESCE(l.ID_ITEM, 0), "
                        "COALESCE(l.ID_MOTIVODEVOLUCAO, 0), SUM(l.VALORTOTALITEM), SUM(l.QUANTIDADE) "
                        "FROM DEVOLUCOESVENDA d JOIN LISTADEVOLUCAOVENDA l ON l.ID_DEVOLUCAO = d.ID_DEVOLUCAO "
                        "WHERE d.ENTRADA >= ? AND d.ENTRADA < ? GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11", (de, ate))]
            except Exception as e:
                log.warning("não deu para ler as notas de devolução (a página Devoluções conta por cliente e dia): %s", e)
                devolucoes_notas_erro = str(e)[:300]
            # O bloqueio dos clientes no cadastro (Reavaliação de Crédito), também à parte: os bloqueados e os que têm
            # alguma observação no campo do bloqueio (só espaços não conta).
            self.estado["etapa"] = "Lendo os bloqueios dos clientes"
            bloqueio_erro = None
            try:
                bloqueios = []
                for i, b, d, o in bd.consulta("SELECT ID_CLIENTE, BLOQUEADO, DATABLOQUEADO, OBSBLOQUEADO FROM CLIENTES "
                                              "WHERE BLOQUEADO = 1 OR OBSBLOQUEADO IS NOT NULL"):
                    bloqueado, observacao = int(b or 0) == 1, _observacao(o)
                    if bloqueado or observacao:
                        bloqueios.append((i, bloqueado, _data_erp(d), observacao))
                dados["clientes_bloqueio"] = bloqueios
            except Exception as e:
                log.warning("não deu para ler o bloqueio dos clientes (a Reavaliação de Crédito fica sem ele): %s", e)
                bloqueio_erro = str(e)[:300]
            # O CNPJ dos clientes (a análise de um cadastro novo liga ao cliente por ele), também à parte.
            self.estado["etapa"] = "Lendo o CNPJ dos clientes"
            cnpj_erro = None
            try:
                dados["clientes_cnpj"] = [(i, c) for i, c in (
                    (i, cnpj_digitos(g)) for i, g in bd.consulta("SELECT ID_CLIENTE, CGC FROM CLIENTES "
                                                                 "WHERE CGC IS NOT NULL")) if c]
            except Exception as e:
                log.warning("não deu para ler o CNPJ dos clientes (a capa de um cadastro novo não liga ao cliente): %s", e)
                cnpj_erro = str(e)[:300]
            # O número do prazo de cada cliente e os prazos do ERP (a gravação do limite e do prazo), também à parte: os
            # dois vêm juntos ou nenhum.
            self.estado["etapa"] = "Lendo os prazos do ERP"
            prazos_erro = None
            try:
                do_cliente = [(i, int(p)) for i, p in bd.consulta(
                    "SELECT ID_CLIENTE, ID_OPCAOPAGAMENTO FROM CLIENTES WHERE ID_OPCAOPAGAMENTO > 0")]
                prazos = [(i, " ".join(str(n or "").split()), int(x or 0)) for i, n, x in bd.consulta(
                    "SELECT ID_OPCAO, NOME, INATIVO FROM OPCAOPAGAMENTO")]
                dados["clientes_prazo"], dados["prazos_erp"] = do_cliente, prazos
                del do_cliente, prazos
            except Exception as e:
                log.warning("não deu para ler os números dos prazos (a página de crédito fica sem a gravação no ERP): %s", e)
                prazos_erro = str(e)[:300]
            # Os funcionários ativos e os setores (a troca de setor do Custo Pessoal), também à parte e juntos.
            self.estado["etapa"] = "Lendo os funcionários e os setores"
            funcionarios_erro = None
            try:
                funcionarios = [(i, c, int(e or 0), int(s or 0)) for i, c, e, s in (
                    (i, _so_digitos(c), e, s) for i, c, e, s in bd.consulta(
                        "SELECT ID_FUNCIONARIO, CPF, ID_EMPRESA, ID_SETOR FROM FUNCIONARIOS "
                        "WHERE COALESCE(INATIVO, 0) = 0")) if len(c) == 11]
                setores = [(i, " ".join(_texto_do_erp(n).split())) for i, n in bd.consulta(
                    "SELECT ID_SETOR, NOME FROM SETORES")]
                dados["funcionarios_erp"], dados["setores_erp"] = funcionarios, setores
                del funcionarios, setores
            except Exception as e:
                log.warning("não deu para ler os funcionários e os setores (a troca de setor fica só no BI): %s", e)
                funcionarios_erro = str(e)[:300]
        # Conectar regrava o cabeçalho do .GDB e muda a data do arquivo. Guardar a data de antes fazia cada
        # extração parecer uma cópia nova (e o painel extraía de novo a cada minuto); a de depois fica parada.
        banco_mtime = copia_mtime if self.ao_vivo else self.banco.stat().st_mtime
        datas =[r[0] for r in dados["vendas_itens"] if r[0] <= hoje]
        dados["info"] = [
            ("data_ref", max(datas).isoformat() if datas else hoje.isoformat()),
            ("extraido_em", dt.datetime.now().isoformat(timespec="seconds")),
            ("banco_mtime", str(banco_mtime)),
            ("banco_copia", dt.datetime.fromtimestamp(copia_mtime).isoformat(timespec="minutes")),
            ("inicio", self.inicio.isoformat()),
            *([("origem", "coletor")] if self.ao_vivo else []),
            *([("pedidos_erro", pedidos_erro)] if pedidos_erro else []),
            *([("pedidos_detalhe_erro", pedidos_detalhe_erro)] if pedidos_detalhe_erro else []),
            *([("rede_erro", rede_erro)] if rede_erro else []),
            *([("credito_erro", credito_erro)] if credito_erro else []),
            *([("parcelas_erro", parcelas_erro)] if parcelas_erro else []),
            *([("brindes_erro", brindes_erro)] if brindes_erro else []),
            *([("comissao_erro", comissao_erro)] if comissao_erro else []),
            *([("comissao_promotores_erro", comissao_promotores_erro)] if comissao_promotores_erro else []),
            *([("devolucoes_notas_erro", devolucoes_notas_erro)] if devolucoes_notas_erro else []),
            *([("bloqueio_erro", bloqueio_erro)] if bloqueio_erro else []),
            *([("cnpj_erro", cnpj_erro)] if cnpj_erro else []),
            *([("parcelas_detalhe_erro", parcelas_detalhe_erro)] if parcelas_detalhe_erro else []),
            *([("prazos_erro", prazos_erro)] if prazos_erro else []),
            *([("funcionarios_erro", funcionarios_erro)] if funcionarios_erro else []),
        ]
        return dados
