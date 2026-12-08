"""As tabelas do cache do ERP que não ficam no recorte do Assistente e que ele lê com consultar_sql: os brindes, as
devoluções nota a nota, os pedidos um a um e os produtos de cada um, as parcelas dos títulos a receber, a comissão (das
vendas e de promotor) e o CNPJ dos clientes.

Por que fora do recorte: algumas são grandes (os itens dos pedidos têm quase 1 milhão de linhas) e poucas perguntas
usam; no recorte, ocupariam a memória de cada acesso o tempo todo. Como as tabelas do banco do painel
(bi/tabelas_painel.py), cada uma é uma tabela extra (TabelasExtras em bi/assistente.py): montada só quando a consulta a
cita, no cursor de uma pergunta, e solta no fim dela. Os dados vêm do cache em partes (Cache.em_partes), para não
juntar tudo de uma vez na memória do Python; os nomes (cliente, vendedor, produto, motivo) vêm das tabelas do recorte,
numa visão por cima dos dados, como em faturamento e devolucoes.

Quem vê (o corte da página de onde vem, como nas tabelas do painel; ids = os vendedores do acesso, tela Usuários):
- brindes, devolucoes_notas, pedidos_venda_detalhe e pedidos_venda_itens: todos os que têm o Assistente, só dos
  vendedores do acesso (o vendedor do brinde, da devolução ou do pedido), como as vendas e as devoluções do recorte;
- parcelas_receber: quem tem a página Reavaliação de Crédito vê as parcelas dos títulos dos vendedores do acesso (o
  vendedor do título, como a lista de títulos de lá); quem tem a página Inadimplência, as dos clientes da carteira
  deles (como lá); com as duas, as duas coisas;
- clientes_cnpj: quem tem a página Reavaliação de Crédito, dos clientes dos vendedores do acesso (da carteira de um
  deles ou com algum título de um deles, como as capas e o Serasa);
- comissoes_vendas, comissoes_percentuais, comissoes_promotores, comissoes_percentuais_promotores e promotores: quem tem
  a aba Comissão das Premiações com os três quadros dela (Premiações › Configurar › Acesso por usuário: linha a linha,
  por vendedor e produto, elas mostrariam o que um quadro tirado esconde); as do vendedor, só dos vendedores do acesso;
  as de promotor, só dos promotores ligados (Premiações › Configurar) a um deles. O administrador vê tudo, inclusive os
  promotores sem ligação.

As outras tabelas do cache já estão no recorte com outro nome ou somadas: vendas e devoluções por cliente e produto
(faturamento e devolucoes; vendas_itens, devolucoes_itens e vendas_clientes_mes são somas delas), as notas de venda
(pedidos), o cadastro, a rede, o limite, o prazo e o bloqueio dos clientes (clientes), os títulos e o que já foi pago
deles (titulos_receber, para quem tem o Crédito), o histórico da carteira, produtos, vendedores e motivos. Os dados de
titulos_detalhes (prazo combinado, nota e venda de origem) vão em cada linha de parcelas_receber.

O código do produto, nestas tabelas, é o do ERP: a troca de código das Configurações das metas (produto que conta como
outro) não é feita. Os nomes e as colunas daqui estão descritos para a IA no ESQUEMA de bi/assistente.py;
tests/test_tabelas_cache.py confere que os dois batem e que cada corte funciona.
"""
from __future__ import annotations

from .acesso import PAGINAS, eh_admin
from .assistente import NOME_TIPO
from .credito import TOLERANCIA, Credito
from .devolucoes import MOTIVOS_TROCA
from .inadimplencia import DIAS_ALTERACAO

# Requisitos: as páginas que liberam a tabela (qualquer uma delas); TODOS = quem tem o Assistente; COMISSAO = a aba
# Comissão da página Premiações, com os três quadros dela (QUADROS_COMISSAO de bi/premiacoes.py).
TODOS = ()
COMISSAO = ("comissao",)
QUADROS_COMISSAO = ("vendedores", "produtos", "terceirizados")  # os de bi/premiacoes.py (que traz o cache junto)
CREDITO = ("credito",)
PARCELAS = ("credito", "inadimplencia")


def _cliente(t: str) -> str:
    """O nome do comprador da linha t, como em faturamento: o do cadastro para CLIENTE; os outros tipos, pelo código."""
    return (f"CASE {t}.tipo_cliente WHEN 'CLIENTE' THEN COALESCE(c.cliente, 'Cliente cód. ' || {t}.id_cliente) "
            + " ".join(f"WHEN '{k}' THEN '{v} cód. ' || {t}.id_cliente" for k, v in NOME_TIPO.items())
            + f" ELSE {t}.tipo_cliente || ' cód. ' || {t}.id_cliente END")


def _vendedor(t: str, coluna: str = "id_vendedor", v: str = "v") -> str:
    return f"COALESCE({v}.vendedor, 'Vendedor ' || {t}.{coluna})"


def _produto(t: str) -> str:
    return f"COALESCE(p.produto, 'Produto ' || {t}.id_produto)"


def _motivo(t: str) -> str:
    return (f"CASE WHEN {t}.id_motivo = 0 THEN 'Sem motivo' "
            f"ELSE COALESCE(mo.motivo, 'Motivo ' || {t}.id_motivo) END")


_DATAS = "year(b.data) AS ano, month(b.data) AS mes"
_JUNTA_VENDEDOR = "LEFT JOIN vendedores v ON v.id_vendedor = b.id_vendedor"
_JUNTA_CLIENTE = "LEFT JOIN clientes c ON c.id_cliente = b.id_cadastro"
_JUNTA_PRODUTO = "LEFT JOIN produtos p ON p.id_produto = b.id_produto"
_JUNTA_MOTIVO = "LEFT JOIN motivos mo ON mo.id_motivo = b.id_motivo"
_TROCA = ", ".join(str(m) for m in MOTIVOS_TROCA)

# nome -> (requisito, colunas dos dados (a tabela "_" + nome), método que carrega, visão sobre {dados}: o que a IA lê)
TABELAS = {
    "brindes": (
        TODOS,
        "data DATE, id_vendedor INTEGER, id_cliente INTEGER, tipo_cliente VARCHAR, id_cadastro INTEGER, "
        "id_produto INTEGER, id_motivo INTEGER, valor DOUBLE, quantidade DOUBLE",
        "_brindes",
        f"SELECT b.data, {_DATAS}, b.id_vendedor, {_vendedor('b')} AS vendedor, b.id_cliente, {_cliente('b')} AS cliente, "
        f"b.tipo_cliente, c.vendedor_carteira, b.id_produto, {_produto('b')} AS produto, "
        f"COALESCE(p.grupo, 'outras') AS grupo, b.id_motivo, {_motivo('b')} AS motivo, "
        f"b.id_motivo IN ({_TROCA}) AS troca, b.valor, b.quantidade "
        f"FROM {{dados}} b {_JUNTA_VENDEDOR} {_JUNTA_CLIENTE} {_JUNTA_PRODUTO} {_JUNTA_MOTIVO}"),
    "devolucoes_notas": (
        TODOS,
        "id_devolucao INTEGER, nota VARCHAR, serie VARCHAR, emissao DATE, data DATE, id_vendedor INTEGER, "
        "id_cliente INTEGER, tipo_cliente VARCHAR, id_cadastro INTEGER, cancelada BOOLEAN, id_produto INTEGER, "
        "id_motivo INTEGER, desconta BOOLEAN, valor DOUBLE, quantidade DOUBLE",
        "_devolucoes_notas",
        f"SELECT b.id_devolucao, b.nota, b.serie, b.emissao, b.data, {_DATAS}, b.id_vendedor, {_vendedor('b')} AS vendedor, "
        f"b.id_cliente, {_cliente('b')} AS cliente, b.tipo_cliente, c.vendedor_carteira, b.cancelada, b.id_produto, "
        f"{_produto('b')} AS produto, COALESCE(p.grupo, 'outras') AS grupo, b.id_motivo, {_motivo('b')} AS motivo, "
        f"b.desconta, b.valor, b.quantidade "
        f"FROM {{dados}} b {_JUNTA_VENDEDOR} {_JUNTA_CLIENTE} {_JUNTA_PRODUTO} {_JUNTA_MOTIVO}"),
    "pedidos_venda_detalhe": (
        TODOS,
        "id_pedido INTEGER, data DATE, criado_em TIMESTAMP, entrega DATE, id_cliente INTEGER, tipo_cliente VARCHAR, "
        "id_cadastro INTEGER, id_vendedor INTEGER, tipopedido VARCHAR, status VARCHAR, status_nome VARCHAR, "
        "cancelada BOOLEAN, origem VARCHAR, id_venda INTEGER, id_brinde INTEGER, nota_fiscal VARCHAR, total DOUBLE, "
        "desconto DOUBLE, peso_liquido DOUBLE",
        "_pedidos_detalhe",
        f"SELECT b.id_pedido, b.data, {_DATAS}, b.criado_em, b.entrega, b.id_vendedor, {_vendedor('b')} AS vendedor, "
        f"b.id_cliente, {_cliente('b')} AS cliente, b.tipo_cliente, c.vendedor_carteira, b.tipopedido, b.status, "
        f"b.status_nome, b.cancelada, b.origem, b.id_venda, b.id_brinde, b.nota_fiscal, b.total, b.desconto, "
        f"b.peso_liquido FROM {{dados}} b {_JUNTA_VENDEDOR} {_JUNTA_CLIENTE}"),
    "pedidos_venda_itens": (
        TODOS,
        "id_pedido INTEGER, id_produto INTEGER, quantidade DOUBLE, preco DOUBLE, preco_tabela DOUBLE, desconto DOUBLE, "
        "total DOUBLE",
        "_pedidos_itens",
        f"SELECT b.id_pedido, b.id_produto, {_produto('b')} AS produto, COALESCE(p.grupo, 'outras') AS grupo, p.unidade, "
        f"b.quantidade, b.preco, b.preco_tabela, b.desconto, b.total FROM {{dados}} b {_JUNTA_PRODUTO}"),
    "parcelas_receber": (
        PARCELAS,
        "id_parcela INTEGER, id_titulo INTEGER, numero INTEGER, id_cliente INTEGER, id_vendedor INTEGER, "
        "id_vendedor_carteira INTEGER, emissao DATE, vencimento DATE, vencimento_anterior DATE, quitacao DATE, "
        "quitado BOOLEAN, parcial BOOLEAN, valor DOUBLE, recebido DOUBLE, juros DOUBLE, abatimento DOUBLE, "
        "saldo DOUBLE, dias_atraso INTEGER, prazo VARCHAR, nota VARCHAR, id_venda INTEGER",
        "_parcelas",
        "SELECT b.id_parcela, b.id_titulo, b.numero, b.id_cliente, COALESCE(c.cliente, 'Cliente cód. ' || b.id_cliente) "
        f"AS cliente, b.id_vendedor, {_vendedor('b')} AS vendedor, b.id_vendedor_carteira, "
        "CASE WHEN b.id_vendedor_carteira IS NOT NULL THEN COALESCE(c.vendedor_carteira, "
        "'Vendedor ' || b.id_vendedor_carteira) END AS vendedor_carteira, b.emissao, b.vencimento, "
        "b.vencimento_anterior, b.quitacao, b.quitado, b.parcial, b.valor, b.recebido, b.juros, b.abatimento, b.saldo, "
        f"b.dias_atraso, CASE WHEN b.quitado THEN 'quitada' WHEN b.dias_atraso > {TOLERANCIA} THEN 'inadimplente' "
        "WHEN b.dias_atraso > 0 THEN 'vencida' ELSE 'a vencer' END AS situacao, b.prazo, b.nota, b.id_venda "
        f"FROM {{dados}} b {_JUNTA_VENDEDOR} LEFT JOIN clientes c ON c.id_cliente = b.id_cliente"),
    "clientes_cnpj": (
        CREDITO,
        "id_cliente INTEGER, cnpj VARCHAR",
        "_cnpj",
        "SELECT b.id_cliente, COALESCE(c.cliente, 'Cliente cód. ' || b.id_cliente) AS cliente, b.cnpj "
        "FROM {dados} b LEFT JOIN clientes c ON c.id_cliente = b.id_cliente"),
    "comissoes_vendas": (
        COMISSAO,
        "data DATE, id_vendedor INTEGER, tipo_cliente VARCHAR, id_produto INTEGER, valor DOUBLE, comissao DOUBLE",
        "_comissoes_vendas",
        f"SELECT b.data, {_DATAS}, b.id_vendedor, {_vendedor('b')} AS vendedor, b.tipo_cliente, b.id_produto, "
        f"{_produto('b')} AS produto, b.valor, b.comissao FROM {{dados}} b {_JUNTA_VENDEDOR} {_JUNTA_PRODUTO}"),
    "comissoes_percentuais": (
        COMISSAO,
        "id_vendedor INTEGER, id_produto INTEGER, pct DOUBLE",
        "_comissoes_percentuais",
        f"SELECT b.id_vendedor, {_vendedor('b')} AS vendedor, b.id_produto, {_produto('b')} AS produto, b.pct "
        f"FROM {{dados}} b {_JUNTA_VENDEDOR} {_JUNTA_PRODUTO}"),
    "comissoes_promotores": (
        COMISSAO,
        "tipo VARCHAR, data DATE, id_promotor INTEGER, promotor VARCHAR, id_vendedor_ligado INTEGER, "
        "id_vendedor INTEGER, tipo_cliente VARCHAR, id_produto INTEGER, id_motivo INTEGER, cancelada BOOLEAN, "
        "valor DOUBLE, comissao DOUBLE",
        "_comissoes_promotores",
        f"SELECT b.tipo, b.data, {_DATAS}, b.id_promotor, b.promotor, b.id_vendedor_ligado, "
        f"CASE WHEN b.id_vendedor_ligado IS NOT NULL THEN {_vendedor('b', 'id_vendedor_ligado', 'l')} END "
        f"AS vendedor_ligado, b.id_vendedor, {_vendedor('b')} AS vendedor, b.tipo_cliente, b.id_produto, "
        f"{_produto('b')} AS produto, b.id_motivo, CASE WHEN b.id_motivo IS NOT NULL THEN {_motivo('b')} END AS motivo, "
        f"b.cancelada, b.valor, b.comissao FROM {{dados}} b {_JUNTA_VENDEDOR} "
        f"LEFT JOIN vendedores l ON l.id_vendedor = b.id_vendedor_ligado {_JUNTA_PRODUTO} {_JUNTA_MOTIVO}"),
    "comissoes_percentuais_promotores": (
        COMISSAO,
        "id_promotor INTEGER, promotor VARCHAR, id_produto INTEGER, pct DOUBLE",
        "_percentuais_promotores",
        f"SELECT b.id_promotor, b.promotor, b.id_produto, {_produto('b')} AS produto, b.pct "
        f"FROM {{dados}} b {_JUNTA_PRODUTO}"),
    "promotores": (
        COMISSAO,
        "id_promotor INTEGER, promotor VARCHAR, inativo BOOLEAN, id_vendedor_ligado INTEGER",
        "_promotores",
        "SELECT b.id_promotor, b.promotor, b.inativo, b.id_vendedor_ligado, CASE WHEN b.id_vendedor_ligado IS NOT NULL "
        f"THEN {_vendedor('b', 'id_vendedor_ligado', 'l')} END AS vendedor_ligado "
        "FROM {dados} b LEFT JOIN vendedores l ON l.id_vendedor = b.id_vendedor_ligado"),
}
# O que falta no cache de cada uma (as marcas de bi/cache.py) e o que a IA ouve enquanto isso.
FALTA = {
    "brindes": (("sem_brindes",), "os brindes ainda não chegaram"),
    "devolucoes_notas": (("sem_devolucoes_notas",), "as devoluções nota a nota ainda não chegaram"),
    "pedidos_venda_detalhe": (("sem_pedidos_detalhe",), "os pedidos um a um ainda não chegaram"),
    "pedidos_venda_itens": (("sem_pedidos_detalhe",), "os pedidos um a um ainda não chegaram"),
    "parcelas_receber": (("sem_credito", "sem_parcelas_detalhe"), "as parcelas dos títulos ainda não chegaram"),
    "clientes_cnpj": (("sem_cnpj",), "os CNPJs dos clientes ainda não chegaram"),
    "comissoes_vendas": (("sem_comissao",), "a comissão das vendas ainda não chegou"),
    "comissoes_percentuais": (("sem_comissao",), "a comissão das vendas ainda não chegou"),
    "comissoes_promotores": (("sem_comissao_promotores",), "a comissão de promotor ainda não chegou"),
    "comissoes_percentuais_promotores": (("sem_comissao_promotores",), "a comissão de promotor ainda não chegou"),
    "promotores": (("sem_comissao_promotores",), "a comissão de promotor ainda não chegou"),
}


def colunas_de(nome: str) -> list[str]:
    """As colunas que a IA lê (as da visão)."""
    visao = TABELAS[nome][3]
    selecao = visao[len("SELECT "):visao.index(" FROM {dados}")]
    nomes, nivel, atual = [], 0, ""
    for ch in selecao + ",":  # separa pelas vírgulas de fora dos parênteses
        if ch == "," and nivel == 0:
            parte = atual.strip()
            nomes.append(parte.rsplit(" AS ", 1)[1] if " AS " in parte else parte.split(".")[-1])
            atual = ""
            continue
        nivel += (ch == "(") - (ch == ")")
        atual += ch
    return nomes


def _marcas(ids) -> str:
    return ",".join("?" * len(ids))


class TabelasDoCache:
    def __init__(self, calc, ligacao_promotores):
        """calc: bi/metas.py Calculadora (o cache e as regras de Metas). ligacao_promotores: função que devolve
        {promotor: vendedor que recebe} (Premiações › Configurar), lida só quando uma tabela de promotor é montada."""
        self.calc = calc
        self.ligacao_promotores = ligacao_promotores

    @staticmethod
    def pode(requisito: tuple, paginas, abas_premiacoes, quadros_comissao=None) -> bool:
        """A pessoa com estas páginas (abas das Premiações e quadros da aba Comissão: None = todos) tem a tabela?"""
        if requisito == TODOS:
            return True
        if requisito == COMISSAO:
            return ("premiacoes" in paginas and (abas_premiacoes is None or "comissao" in abas_premiacoes)
                    and (quadros_comissao is None or set(QUADROS_COMISSAO) <= set(quadros_comissao)))
        return any(p in paginas for p in requisito)

    @staticmethod
    def motivo(nome: str, requisito: tuple) -> str:
        if requisito == COMISSAO:
            return (f"a tabela {nome} só existe para quem tem a aba Comissão da página Premiações com os três quadros "
                    "dela (Comissão dos vendedores, Comissão por produto e Terceirizados e PJ)")
        return f"a tabela {nome} só existe para quem tem a página " + " ou a página ".join(PAGINAS[p] for p in requisito)

    def extras(self, usuario: dict, paginas, abas_premiacoes, ids, quadros_comissao=None) -> tuple[dict, dict]:
        """(tabelas, negadas) para TabelasExtras: as tabelas que esta pessoa tem e, das outras, o motivo. paginas: as do
        acesso dela; abas_premiacoes e quadros_comissao: as abas das Premiações e os quadros da aba Comissão dela (None =
        todos). ids: função que devolve os vendedores do acesso (None = todos), chamada só quando uma tabela é
        montada."""
        paginas = set(paginas or ())
        if eh_admin(usuario):
            abas_premiacoes = quadros_comissao = None
        tabelas, negadas = {}, {}
        for nome, (requisito, colunas, metodo, visao) in TABELAS.items():
            if self.pode(requisito, paginas, abas_premiacoes, quadros_comissao):
                tabelas[nome] = (colunas, lambda n=nome, m=metodo: self._carregar(n, m, paginas, ids()), visao)
            else:
                negadas[nome] = self.motivo(nome, requisito)
        return tabelas, negadas

    def _carregar(self, nome: str, metodo: str, paginas: set, ids):
        cache = self.calc.cache
        if not cache.pronto():
            raise RuntimeError("os dados ainda estão sendo preparados")
        marcas, aviso = FALTA[nome]
        if any(getattr(cache, m) for m in marcas):
            raise RuntimeError(f"{aviso} do computador da empresa; a tabela {nome} fica pronta depois da "
                               "próxima atualização")
        sql, params = getattr(self, metodo)(paginas, ids)
        return cache.em_partes(sql, params)

    @staticmethod
    def _dos_vendedores(coluna: str, ids) -> tuple[str, list]:
        """(condição SQL, parâmetros): a coluna é um dos vendedores do acesso (None = todos)."""
        if ids is None:
            return "TRUE", []
        if not ids:
            return "FALSE", []
        return f"{coluna} IN ({_marcas(ids)})", sorted(ids)

    # --- vendas: todos os que têm o Assistente -------------------------------------------------------------
    def _brindes(self, paginas, ids):
        onde, params = self._dos_vendedores("id_vendedor", ids)
        return ("SELECT data, id_vendedor, id_cliente, tipocliente, CASE WHEN tipocliente = 'CLIENTE' THEN id_cliente "
                "END, id_produto, id_motivo, valor, quantidade FROM brindes_clientes_itens "
                f"WHERE {onde} ORDER BY data", params)

    def _devolucoes_notas(self, paginas, ids):
        regras = self.calc.regras()
        onde, params = self._dos_vendedores("id_vendedor", ids)
        motivos = sorted(regras.motivos)
        desconta = (f"(id_motivo IN ({_marcas(motivos)}) AND NOT (cancelada AND ?))" if motivos else "FALSE")
        return ("SELECT id_devolucao, nota, serie, emissao, data, id_vendedor, id_cliente, tipocliente, "
                "CASE WHEN tipocliente = 'CLIENTE' THEN id_cliente END, cancelada, id_produto, id_motivo, "
                f"{desconta}, valor, quantidade FROM devolucoes_notas WHERE {onde}",
                [*(motivos + [bool(regras.ignorar_canceladas)] if motivos else []), *params])

    def _pedidos_detalhe(self, paginas, ids):
        onde, params = self._dos_vendedores("id_vendedor", ids)
        return ("SELECT id, data, criado_em, entrega, id_cliente, tipocliente, CASE WHEN tipocliente = 'CLIENTE' "
                "THEN id_cliente END, id_vendedor, tipopedido, status, status_nome, cancelada, origem, id_venda, "
                f"id_brinde, nota_fiscal, total, desconto, peso_liquido FROM pedidos_venda_detalhe WHERE {onde}", params)

    def _pedidos_itens(self, paginas, ids):
        colunas = "SELECT id_pedido, id_produto, quantidade, preco, preco_tabela, desconto, total FROM pedidos_venda_itens"
        if ids is None:
            return colunas, []
        onde, params = self._dos_vendedores("id_vendedor", ids)
        return f"{colunas} WHERE id_pedido IN (SELECT id FROM pedidos_venda_detalhe WHERE {onde})", params

    # --- crédito e inadimplência ---------------------------------------------------------------------------
    def _parcelas(self, paginas, ids):
        """Uma parcela por linha, com as contas da página Inadimplência (bi/inadimplencia.py, _base): o que falta pagar
        (saldo), a quitação só na parcela quitada, juros e abatimento só do pagamento, o vencimento anterior só quando
        mudou mais de DIAS_ALTERACAO dias, e os dias de atraso até o dia da cópia do banco do ERP."""
        if ids is None:
            onde, params = "TRUE", []
        else:
            partes, params = [], []
            if "credito" in paginas:  # a lista de títulos do Crédito: pelo vendedor do título
                cond, p = self._dos_vendedores("t.id_vendedor", ids)
                partes.append(cond)
                params += p
            if "inadimplencia" in paginas:  # a Inadimplência: pelo vendedor da carteira do cliente
                cond, p = self._dos_vendedores("c.id_vendedor", ids)
                partes.append(cond)
                params += p
            onde = "(" + " OR ".join(partes or ["FALSE"]) + ")"
        hoje = self.calc.cache.dia_da_copia()
        return (
            "SELECT p.id, p.id_titulo, p.numero, t.id_cliente, t.id_vendedor, NULLIF(c.id_vendedor, 0), t.emissao, "
            f"p.vencimento, CASE WHEN abs(date_diff('day', p.vencimento_anterior, p.vencimento)) > {DIAS_ALTERACAO} "
            "THEN p.vencimento_anterior END, CASE WHEN p.quitado = 1 THEN COALESCE(p.quitacao, t.quitacao) END, "
            "p.quitado = 1, p.parcial = 1, p.valor, COALESCE(p.recebido, 0), "
            "CASE WHEN p.quitado = 1 THEN COALESCE(p.juros, 0) ELSE 0 END, "
            "CASE WHEN p.quitado = 1 THEN COALESCE(p.abatimento, 0) ELSE 0 END, "
            "CASE WHEN p.quitado = 1 THEN 0 ELSE GREATEST(p.valor - COALESCE(p.recebido, 0), 0) END, "
            "date_diff('day', p.vencimento, CASE WHEN p.quitado = 1 THEN COALESCE(p.quitacao, t.quitacao) ELSE ? END), "
            "d.prazo, d.nota, d.id_venda "
            "FROM parcelas_receber p JOIN titulos_receber t ON t.id = p.id_titulo "
            "LEFT JOIN titulos_detalhes d ON d.id = p.id_titulo LEFT JOIN clientes c ON c.id = t.id_cliente "
            f"WHERE {onde}", [hoje, *params])

    def _cnpj(self, paginas, ids):
        if ids is None:
            onde, params = "TRUE", []
        elif self.calc.cache.sem_credito:  # sem os títulos no cache, só a carteira
            onde, params = self._dos_vendedores("c.id_vendedor", ids)
        else:
            onde, params = Credito._do_acesso(ids)
        return f"SELECT k.id, k.cnpj FROM clientes_cnpj k JOIN clientes c ON c.id = k.id WHERE {onde}", params

    # --- comissão (aba Comissão das Premiações) ------------------------------------------------------------
    def _comissoes_vendas(self, paginas, ids):
        onde, params = self._dos_vendedores("id_vendedor", ids)
        return ("SELECT data, id_vendedor, tipocliente, id_produto, valor, comissao FROM comissoes_vendas "
                f"WHERE {onde} ORDER BY data", params)

    def _comissoes_percentuais(self, paginas, ids):
        onde, params = self._dos_vendedores("id_vendedor", ids)
        return f"SELECT id_vendedor, id_produto, pct FROM comissoes_percentuais WHERE {onde}", params

    def _ligacao(self) -> dict[int, int]:
        """{promotor: vendedor que recebe}, a ligação de Premiações › Configurar."""
        return {int(p): int(v) for p, v in (self.ligacao_promotores() or {}).items()}

    @staticmethod
    def _ligado(coluna: str, ligacao: dict[int, int]) -> tuple[str, list]:
        """(SQL, parâmetros): o vendedor que recebe pelo promotor da coluna (vazio = promotor sem ligação)."""
        if not ligacao:
            return "CAST(NULL AS INTEGER)", []
        casos = " ".join("WHEN ? THEN ?" for _ in ligacao)
        return f"CAST(CASE {coluna} {casos} END AS INTEGER)", [x for par in sorted(ligacao.items()) for x in par]

    @staticmethod
    def _dos_ligados(coluna: str, ligacao: dict[int, int], ids) -> tuple[str, list]:
        """(condição SQL, parâmetros): o promotor da coluna está ligado a um vendedor do acesso (None = todos, ligados
        ou não)."""
        if ids is None:
            return "TRUE", []
        promotores = sorted(p for p, v in ligacao.items() if v in ids)
        if not promotores:
            return "FALSE", []
        return f"{coluna} IN ({_marcas(promotores)})", promotores

    def _comissoes_promotores(self, paginas, ids):
        ligacao = self._ligacao()
        ligado, p_ligado = self._ligado("c.id_promotor", ligacao)
        onde, params = self._dos_ligados("c.id_promotor", ligacao, ids)
        return (f"SELECT c.tipo, c.data, c.id_promotor, pr.nome, {ligado}, c.id_vendedor, c.tipocliente, c.id_produto, "
                "c.id_motivo, c.cancelada, c.valor, c.comissao FROM comissoes_promotores c "
                f"LEFT JOIN promotores pr ON pr.id = c.id_promotor WHERE {onde} ORDER BY c.data", p_ligado + params)

    def _percentuais_promotores(self, paginas, ids):
        onde, params = self._dos_ligados("c.id_promotor", self._ligacao(), ids)
        return ("SELECT c.id_promotor, pr.nome, c.id_produto, c.pct FROM comissoes_percentuais_promotores c "
                f"LEFT JOIN promotores pr ON pr.id = c.id_promotor WHERE {onde}", params)

    def _promotores(self, paginas, ids):
        ligacao = self._ligacao()
        ligado, p_ligado = self._ligado("c.id", ligacao)
        onde, params = self._dos_ligados("c.id", ligacao, ids)
        return (f"SELECT c.id, c.nome, c.inativo = 1, {ligado} FROM promotores c WHERE {onde} ORDER BY c.id",
                p_ligado + params)
