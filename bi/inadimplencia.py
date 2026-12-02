"""Inadimplência (página Inadimplência): quanto os clientes devem em atraso, se está melhorando, quem cobrar primeiro,
onde está concentrado e como os clientes pagam.

Parcela a parcela: a conta é parcela a parcela (parcelas_receber): cada parcela vale pelo próprio vencimento e pelo
que falta pagar (valor − recebido, nunca menos que zero; a parcela quitada vale zero, e a parcela em aberto com meio
centavo ou menos a pagar não entra no valor inadimplente nem no total em aberto). O Crédito soma o valor cheio do
título e o Manejo o que falta por título, os dois pelo vencimento da última parcela; por isso os três números diferem
(o README explica).

O que entra: os títulos a receber de venda (origem VENDA no ERP), de cliente do cadastro (tipocliente CLIENTE) e não
cancelados, de todo o histórico; o filtro é feito na extração (bi/cache.py). Título de outra origem ou de outro tipo
de cadastro fica fora, e o título cancelado some da conta, inclusive do histórico.

Regras fixas e o que vem de fora: a página não tem tela de Configurar; os números das regras são constantes do código:
tolerância de 7 dias (TOLERANCIA, de bi/credito.py, a mesma do Crédito), as faixas de atraso, 24 fins de mês na
evolução e 12 na média, 12 meses mais o atual nos gráficos por mês, 365 dias nas vendas a prazo, na pontualidade e no
"de cada R$ 100", e 90, 30 e 180 dias e 3 meses nos alertas. De fora vêm: a carteira (o vendedor do cliente no
cadastro do ERP), a equipe do vendedor (Metas › Configurar › Vendedores ou, para quem não está lá, o supervisor dele
no ERP) e o acesso de quem está olhando (tela Usuários).

Inadimplente, vencido e a vencer: dias de atraso = hoje − vencimento da parcela, em dias corridos.
- Inadimplente: parcela em aberto vencida há mais de 7 dias (8 dias ou mais).
- Vencido: de 1 a 7 dias, inclusive (dentro da tolerância: ainda não é inadimplência).
- A vencer: até o dia do vencimento (quem vence hoje ainda é a vencer).
"Valor inadimplente" é a soma do que falta pagar das parcelas inadimplentes; "Total em aberto", a do que falta de
todas as parcelas em aberto, vencidas ou não; "Clientes inadimplentes", os clientes com pelo menos uma parcela
inadimplente. O quadro "O que está em aberto" divide o total em aberto nesses três grupos. Parcela em aberto com
vencimento a mais de 2 anos (730 dias) no futuro é data digitada errada no ERP: conta como a vencer, com aviso.

Hoje: o dia da cópia do banco do ERP (cache.dia_da_copia), como no Manejo e no CRM; se o cache não traz esse dia, vale
o dia da extração.

De quem é: do vendedor que tem o cliente na carteira hoje (clientes.id_vendedor), e não do vendedor do título; a lista
marca "vendido por outro vendedor" quando alguma parcela inadimplente é de título de outro vendedor. Cliente sem
vendedor na carteira fica em "Sem vendedor". O supervisor é o do cadastro do vendedor no ERP ("Sem supervisor" quando
ele não tem).

Região e acesso: a região é a das Devoluções (BA e Edir = BA, ES = ES, sem equipe = Terceirizados). Quem tem lista de
vendedores ou de equipes no acesso vê só as carteiras deles: com "só as equipes", as dos vendedores das equipes
marcadas, sem Terceirizados; com "só alguns", as dos vendedores da lista, e o vendedor sem equipe que estiver nela
aparece em Terceirizados. A conta OCULTO só entra para quem não tem limite ("todos"), dentro de Terceirizados; nas
Devoluções ela não entra para ninguém. Os filtros de região, supervisor e vendedores valem para as quatro abas.

% das vendas e % do em aberto: "% das vendas a prazo" = valor inadimplente ÷ vendas a prazo de 12 meses. Vendas a
prazo de 12 meses (o divisor do %) é o total, pelo valor cheio, dos títulos emitidos nos 365 dias até o dia, pagos ou
não, para os clientes que hoje estão nas carteiras do recorte. "% do que está em aberto" = valor inadimplente ÷ total
em aberto. Nas tabelas da aba Vendedores, o % das vendas a prazo de cada linha usa os títulos emitidos para os
clientes daquela linha.

Comparações (fim do mês anterior e média de 12 meses): os cartões da Visão geral comparam hoje com o último dia do mês
anterior e com a média dos 12 últimos fins de mês. A média do valor inadimplente e a dos clientes é a soma dos 12 fins
de mês ÷ 12. A média de cada % é a média simples dos % dos fins de mês (soma dos % ÷ número de meses), e não o total ÷
total. Atenção: na página Devoluções a média de 6 meses de um % é feita do outro jeito: total dos meses ÷ venda dos
meses.

Histórico (evolução em 24 meses): o ERP só guarda o estado de hoje, então o fim de cada mês (os 24 antes do mês atual)
é refeito pelas datas — a parcela emitida até o dia, ainda não paga no dia (a paga no próprio dia já conta como paga)
e vencida há mais de 7 dias naquele dia. A parcela que segue em aberto entra pelo que falta hoje (o pagamento em parte
não tem data) e a que foi paga depois do dia, pelo valor cheio; a carteira é a de hoje; o título cancelado depois
some; a parcela com o vencimento alterado conta pelo novo. O divisor do % de cada fim de mês são os títulos emitidos
nos 365 dias até ele.

Modo por título: sem as parcelas uma a uma no cache (PC com o código anterior), a página conta por título: o
vencimento da última parcela e o que falta do título (titulos_parcelas), com aviso. Todas as contas usam a mesma
"base" (uma parcela por linha), então rodam igual nos dois modos; só o prazo, a nota, os juros e os abatimentos ficam
de fora. Se nem o que já foi pago de cada título está no cache, o título em aberto conta pelo valor cheio.

Faixas de atraso: o valor inadimplente de hoje pelos dias de atraso de cada parcela: 8 a 15, 16 a 30, 31 a 60, 61 a 90
e 91 a 180 dias (com os dois extremos) e mais de 180 dias. O % de cada faixa é sobre o valor inadimplente; o cliente
com parcelas em faixas diferentes é contado em cada uma. "Há mais de 1 ano" são as parcelas com mais de 365 dias de
atraso. Na lista de cobrança, a faixa do cliente é a da parcela inadimplente mais antiga.

Entrou × regularizado: por mês (os 12 anteriores e o atual, até hoje), "entrou" é o valor cheio das parcelas que não
foram pagas até 7 dias depois do vencimento, contadas no mês do 8º dia de atraso (vencimento + 8 dias). "Segue em
aberto" é o que falta pagar hoje dessas parcelas; "já foi pago" é a diferença (entrou − segue em aberto), que inclui o
pagamento em parte.

Lista de cobrança: uma linha por cliente com pelo menos uma parcela inadimplente, do maior valor inadimplente para o
menor.
- Inadimplente e Parcelas: só as parcelas inadimplentes. Dias: o atraso da parcela inadimplente mais antiga.
- Total em aberto: tudo o que o cliente tem a pagar, vencido ou não.
- Limite de crédito: o do cadastro do ERP; "% em uso" = total em aberto ÷ limite. Cliente com limite zero ou vazio
  fica sem limite e sem %.
- Bloqueio no ERP: o do cadastro hoje.
- Última compra: a mais recente entre o último título emitido e a última nota de venda (à vista também).
- Último pagamento: a quitação mais recente de uma parcela do cliente.
- Meses com atraso: em quantos meses diferentes dos últimos 12 meses (365 dias até hoje) alguma parcela do cliente
  completou 8 dias de atraso, paga depois ou ainda em aberto; o mês é o do dia em que completou os 8 dias.
- Parcelas do cliente (a linha aberta): todas as parcelas em aberto dele; "vencimento alterado" só aparece quando a
  mudança passou de 3 dias.
- Nos 10 e nos 20 maiores: a parte do valor inadimplente da lista que está nos clientes que mais devem.
- Excel e PDF: as linhas e a ordem da tela, lidas de novo com o acesso de quem baixa.

Alertas da lista: cada alerta mostra os clientes da lista que caem nele e o valor inadimplente deles.
- Vendeu para inadimplente: o cliente recebeu título novo nos últimos 90 dias e, no dia da emissão, tinha em outro
  título uma parcela vencida há mais de 7 dias e ainda não paga.
- Sem bloqueio no ERP: a parcela mais antiga passa de 30 dias de atraso e o cadastro não está bloqueado (o alerta só
  existe quando o bloqueio veio no cache).
- Acima do limite: o total em aberto passa do limite de crédito do cadastro (só para quem tem limite maior que zero).
- Reincidente: 3 ou mais "meses com atraso".
- Mais de 180 dias: a parcela mais antiga passa de 180 dias de atraso.
O cartão "Vendido a quem já devia" é mais largo que o alerta: soma o valor cheio de todos esses títulos novos dos
últimos 90 dias, de todo cliente do recorte, mesmo de quem já pagou a dívida depois.

Aba Vendedores: as mesmas colunas por supervisor, por vendedor (o da carteira), por cidade e por área do cadastro do
cliente e por prazo combinado (o prazo do título, como foi vendido; só no modo parcela a parcela): valor inadimplente,
% das vendas a prazo, clientes e parcelas inadimplentes, total em aberto, vendas a prazo em 12 meses e pontualidade.
Só aparece a linha que tem algum valor em aberto, vendido a prazo nos 12 meses ou vencido na janela da pontualidade.
O total é a soma dos vendedores.

Pontualidade: é por valor, e não por quantidade. Do valor cheio das parcelas vencidas há mais de 7 dias e há no máximo
372 (uma janela de 365 dias; a parcela ainda dentro da tolerância fica de fora), a parte quitada até 7 dias depois do
vencimento. A parcela ainda em aberto conta inteira como não paga em dia, mesmo paga em parte. Atenção: no parecer do
Crédito (bi/credito.py) "pontualidade" é outra conta, por quantidade de títulos: títulos quitados até 7 dias depois do
vencimento ÷ títulos quitados, entre os emitidos nos últimos 365 dias; lá o título em aberto não entra.

Como foi pago: aba Pagamento, por mês de vencimento (os 12 anteriores e o atual, até hoje). O valor cheio das parcelas
que venceram no mês é dividido por quando foram quitadas: até o dia do vencimento; de 1 a 7 dias depois; de 8 a 30; de
31 a 60; mais de 60 dias depois; ou ainda em aberto. A parcela em aberto entra pelo valor inteiro, mesmo paga em
parte, para as partes somarem o total. O mês só fica completo 60 dias depois do fim dele: até lá o que segue em aberto
ainda pode ser pago.

De cada R$ 100: de cada R$ 100 que vencem, quanto passa de cada marca sem ser pago. As marcas são 0 (o dia do
vencimento), 7, 15, 30, 60 e 90 dias. Para a marca N: do valor cheio das parcelas vencidas há mais de N dias e há no
máximo 365 + N (para dar tempo de passar), a parte que não estava quitada N dias depois do vencimento (quitada depois
disso ou ainda em aberto), × 100. O cartão "Passam de 7 dias" é a marca 7; "Passam do dia do vencimento", a marca 0.

Recebido por mês: aba Pagamento, por mês do pagamento (os 12 anteriores e o atual): só as parcelas quitadas no mês.
- Recebido: a soma do valor de face dessas parcelas. Juros não entram, abatimento não é descontado e o pagamento em
  parte de parcela ainda aberta não aparece.
- Parcela com mais de 730 dias entre a emissão e o vencimento, ou com emissão depois de hoje (data digitada errada no
  ERP), fica fora da tabela inteira.
- Com atraso: as quitadas mais de 7 dias depois do vencimento (quantidade e % do valor recebido). Atraso médio: a
  média simples dos dias de atraso dessas.
- Prazo combinado e prazo real: os dias da emissão ao vencimento e da emissão ao pagamento, na média ponderada pelo
  valor da parcela.
- Juros recebidos e abatimentos dados: os lançados no pagamento das parcelas quitadas no mês (só no modo parcela a
  parcela).
Os cartões de prazo, atraso médio e juros usam o último mês fechado que teve pagamento.

Arredondamento: a resposta da página sai com 4 casas decimais, o que dá R$ com centavos e % com até duas casas.
"""
from __future__ import annotations

import calendar
import datetime as dt
from collections import defaultdict, namedtuple

from .credito import TOLERANCIA, dias_prazo
from .devolucoes import NOME_REGIAO, REGIOES, Devolucoes, regiao_do_grupo
from .manejo import nome_erp
from .metas import Calculadora, nome_bonito, nome_vendedor
from .sugestao import curto_mes, indice, rotulo_mes, texto_mes

ABAS = ("geral", "cobranca", "vendedores", "pagamento")
# Faixas de atraso da parcela inadimplente, em dias (a última não tem fim). As quatro primeiras são as do Serasa.
FAIXAS = ((8, 15), (16, 30), (31, 60), (61, 90), (91, 180), (181, None))
MESES_EVOLUCAO = 24   # fins de mês do gráfico de evolução
MESES_MEDIA = 12      # fins de mês da média com que o cartão é comparado
MESES_FLUXO = 12      # meses antes do atual nos gráficos por mês (entrou × regularizado, vencimento, pagamento)
JANELA = 365          # dias das vendas a prazo, da pontualidade e do "de cada R$ 100"
PASSOS = (0, 7, 15, 30, 60, 90)  # "de cada R$ 100 que vencem, quanto passa de N dias" (0 = passa do vencimento)
DIAS_VENDA_ALERTA = 90   # vendeu a prazo nos últimos N dias para quem já estava inadimplente
DIAS_SEM_BLOQUEIO = 30   # inadimplente há mais de N dias e sem bloqueio no ERP
MESES_REINCIDENTE = 3    # atrasou mais de 7 dias em N ou mais meses dos últimos 12
DIAS_ANTIGO = 180        # vencido há mais de N dias: pouca chance de receber
DIAS_MUITO_ANTIGO = 365  # "dos quais R$ X há mais de 1 ano"
DIAS_PRAZO_ABSURDO = 730  # vencimento a mais de 2 anos da emissão ou de hoje: data digitada errada no ERP
# O "vencimento alterado" só aparece quando mudou mais que isto: quase toda parcela tem o vencimento acertado em 1 a 3
# dias (85% das alteradas desde dez/25), o que não é um adiamento combinado com o cliente.
DIAS_ALTERACAO = 3
SEM_PRAZO = "Sem prazo no título"



def alertas_da_lista(modo: str = "parcelas") -> tuple:
    """(id, nome, descrição) de cada alerta da lista de cobrança; o texto fala de parcela ou, no modo por título, de
    título."""
    vencida = "título vencido" if modo == "titulos" else "parcela vencida"
    return (
        ("vendeu", "Vendeu para inadimplente",
         f"Recebeu venda a prazo nos últimos {DIAS_VENDA_ALERTA} dias quando já tinha {vencida} há mais de "
         f"{TOLERANCIA} dias."),
        ("sem_bloqueio", "Sem bloqueio no ERP",
         f"Tem {vencida} há mais de {DIAS_SEM_BLOQUEIO} dias e o cadastro não está bloqueado no ERP."),
        ("acima_limite", "Acima do limite", "O total em aberto passa do limite de crédito do cadastro."),
        ("reincidente", "Reincidente",
         f"Atrasou mais de {TOLERANCIA} dias em {MESES_REINCIDENTE} ou mais meses dos últimos 12."),
        ("antigo", f"Mais de {DIAS_ANTIGO} dias", f"Tem {vencida} há mais de {DIAS_ANTIGO} dias."),
    )


ALERTAS = alertas_da_lista()

# Uma parcela em aberto de hoje. de: quantas parcelas o título tem (None no modo por título); dias: de atraso (negativo
# = ainda vai vencer); saldo: o que falta pagar.
Aberta = namedtuple("Aberta", "parcela titulo numero de cliente vendedor_titulo emissao vencimento vencimento_anterior "
                              "valor saldo prazo nota resp dias")


# --- funções puras ---------------------------------------------------------------------------
def _div(a: float, b: float | None) -> float | None:
    return a / b if b else None


def _iso(d: dt.date | None) -> str | None:
    return d.isoformat() if d else None


def _arredondar(x):
    """Os números com 4 casas (centavos e o % com duas casas sobram): a resposta fica menor."""
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {k: _arredondar(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_arredondar(v) for v in x]
    return x


def _fim(i: int) -> dt.date:
    a, m = i // 12, i % 12 + 1
    return dt.date(a, m, calendar.monthrange(a, m)[1])


def _inicio(i: int) -> dt.date:
    return dt.date(i // 12, i % 12 + 1, 1)


def _mes(i: int) -> dict:
    return {"valor": texto_mes(i), "rotulo": rotulo_mes(i), "curto": curto_mes(i)}


def fins_de_mes(hoje: dt.date, n: int) -> list[dt.date]:
    """O último dia de cada um dos n meses antes do mês de hoje, do mais antigo ao mais recente."""
    atual = indice(hoje)
    return [_fim(i) for i in range(atual - n, atual)]


def id_faixa(faixa: tuple[int, int | None]) -> str:
    return f"{faixa[0]}-{faixa[1]}" if faixa[1] else f"{faixa[0]}+"


def nome_faixa(faixa: tuple[int, int | None]) -> str:
    return f"{faixa[0]} a {faixa[1]} dias" if faixa[1] else f"Mais de {faixa[0] - 1} dias"


def faixa_de(dias: int) -> str | None:
    """A faixa de atraso de uma parcela ("8-15" … "181+"); None enquanto não é inadimplente."""
    for f in FAIXAS:
        if dias >= f[0] and (f[1] is None or dias <= f[1]):
            return id_faixa(f)
    return None


def situacao_aberta(dias: int) -> str:
    return "inadimplente" if dias > TOLERANCIA else "vencido" if dias > 0 else "a_vencer"


def nome_prazo(prazo: str | None) -> str:
    """'14 E 21 DIAS' -> '14 e 21 dias'; 'A VISTA' -> 'À vista'; vazio -> 'Sem prazo no título'."""
    t = " ".join(str(prazo or "").split()).lower()
    if not t:
        return SEM_PRAZO
    return "À vista" if t in ("a vista", "à vista") else t


def _ordem_prazo(prazo: str | None):
    dias = dias_prazo(prazo)
    return (0, dias[-1], len(dias), prazo) if dias else (1, 0, 0, prazo or "")


def concentracao(valores: list[float]) -> dict:
    """Quanto do total está nos 10 e nos 20 maiores (fração de 0 a 1)."""
    ordenados = sorted((v for v in valores if v > 0), reverse=True)
    total = sum(ordenados)
    return {"total": total, "clientes": len(ordenados),
            "top10": _div(sum(ordenados[:10]), total), "top20": _div(sum(ordenados[:20]), total)}


def _ints(ids) -> str:
    """Lista de inteiros como literal do DuckDB (vai dentro do SQL: são só números)."""
    return "[" + ", ".join(str(int(i)) for i in ids) + "]::INTEGER[]"


def _dia(d: dt.date) -> str:
    return f"DATE '{d.isoformat()}'"


def _primeiro_nome(nome: str | None) -> str:
    partes = " ".join(str(nome or "").split()).split(" ")
    return partes[0].capitalize() if partes and partes[0] else ""


# --- a página -------------------------------------------------------------------------------
class Inadimplencia:
    def __init__(self, calc: Calculadora, nomes_vendedores):
        """nomes_vendedores: função que devolve {id: nome} (o do cadastro do ERP; a mesma das Devoluções)."""
        self.calc = calc
        self.nomes = nomes_vendedores

    # --- apoio --------------------------------------------------------------------------------
    def _conferir(self) -> None:
        cache = self.calc.cache
        if not cache.pronto():
            raise RuntimeError("os dados ainda estão sendo preparados")
        if cache.sem_credito:
            if cache.info.get("credito_erro"):
                raise RuntimeError("não deu para ler os títulos a receber no banco do ERP; o computador da empresa "
                                   "tenta de novo na próxima cópia do banco")
            raise RuntimeError("os títulos a receber ainda não chegaram do computador da empresa; a página aparece "
                               "depois da próxima atualização")
        if cache.antigo or cache.sem_detalhe:
            raise RuntimeError("o cadastro dos clientes ainda não chegou do computador da empresa; a página aparece "
                               "depois da próxima atualização")

    def hoje(self) -> dt.date:
        return self.calc.cache.dia_da_copia()

    def modo(self) -> str:
        return "titulos" if self.calc.cache.sem_parcelas_detalhe else "parcelas"

    def _base(self) -> str:
        """Uma parcela por linha, com as mesmas colunas nos dois modos. saldo: o que falta pagar (0 na quitada); a
        quitação só vale na parcela quitada; vencimento_anterior: só quando o vencimento mudou mais de DIAS_ALTERACAO
        dias; resp: o vendedor que tem o cliente na carteira hoje (0 = sem vendedor)."""
        cache = self.calc.cache
        if not cache.sem_parcelas_detalhe:
            return (
                "SELECT p.id AS id_parcela, p.id_titulo, p.numero, t.id_cliente, t.id_vendedor AS vendedor_titulo, "
                "t.emissao, p.vencimento, "
                f"CASE WHEN abs(date_diff('day', p.vencimento_anterior, p.vencimento)) > {DIAS_ALTERACAO} "
                "THEN p.vencimento_anterior END AS vencimento_anterior, "
                "CASE WHEN p.quitado = 1 THEN COALESCE(p.quitacao, t.quitacao) END AS quitacao, p.quitado = 0 AS aberta, "
                "p.valor, CASE WHEN p.quitado = 1 THEN 0 ELSE GREATEST(p.valor - COALESCE(p.recebido, 0), 0) END AS saldo, "
                "CASE WHEN p.quitado = 1 THEN COALESCE(p.juros, 0) ELSE 0 END AS juros, "
                "CASE WHEN p.quitado = 1 THEN COALESCE(p.abatimento, 0) ELSE 0 END AS abatimento, "
                "d.prazo, d.nota, COALESCE(c.id_vendedor, 0) AS resp "
                "FROM parcelas_receber p JOIN titulos_receber t ON t.id = p.id_titulo "
                "LEFT JOIN titulos_detalhes d ON d.id = p.id_titulo LEFT JOIN clientes c ON c.id = t.id_cliente")
        junta, pago = ("", "0") if cache.sem_parcelas else (" LEFT JOIN titulos_parcelas p ON p.id = t.id",
                                                           "COALESCE(p.pago, 0)")
        return (
            "SELECT t.id AS id_parcela, t.id AS id_titulo, CAST(NULL AS INTEGER) AS numero, t.id_cliente, "
            "t.id_vendedor AS vendedor_titulo, t.emissao, t.vencimento, CAST(NULL AS DATE) AS vencimento_anterior, "
            "CASE WHEN t.quitado = 1 THEN t.quitacao END AS quitacao, t.quitado = 0 AS aberta, t.total AS valor, "
            f"CASE WHEN t.quitado = 1 THEN 0 ELSE GREATEST(t.total - {pago}, 0) END AS saldo, "
            "CAST(0 AS DOUBLE) AS juros, CAST(0 AS DOUBLE) AS abatimento, CAST(NULL AS VARCHAR) AS prazo, "
            "CAST(NULL AS VARCHAR) AS nota, COALESCE(c.id_vendedor, 0) AS resp "
            f"FROM titulos_receber t{junta} LEFT JOIN clientes c ON c.id = t.id_cliente")

    def _nomes_curtos(self) -> dict[int, str]:
        """O nome de cada vendedor: o do cadastro do ERP (nomes_vendedores)."""
        nomes = {vid: n for vid, nome in self.calc.nomes_erp().items() if (n := nome_vendedor(nome))}
        nomes.update(self.nomes() or {})
        return nomes

    @staticmethod
    def _nome_vendedor(nomes: dict, vid: int) -> str:
        return nomes.get(vid) or ("Sem vendedor" if not vid else f"Vendedor {vid}")

    def _vendedores(self) -> dict[int, dict]:
        """Todo vendedor do cadastro ou com cliente na carteira (0 = sem vendedor): o nome e o supervisor do ERP
        (0 = sem supervisor)."""
        consulta = self.calc.cache.consulta
        nomes = self._nomes_curtos()
        sup = {v: (s or 0, n) for v, s, n in consulta("SELECT id, id_supervisor, supervisor FROM vendedores")}
        ids = set(sup) | {v for (v,) in consulta("SELECT DISTINCT COALESCE(id_vendedor, 0) FROM clientes")} | {0}
        return {v: {"id": v, "nome": self._nome_vendedor(nomes, v), "supervisor": sup.get(v, (0, None))[0],
                    "supervisor_erp": sup.get(v, (0, None))[1]} for v in ids}

    @staticmethod
    def _nomes_supervisores(vend: dict[int, dict]) -> dict[int, str]:
        """O primeiro nome de cada supervisor; o nome inteiro quando dois começam igual."""
        inteiros = {v["supervisor"]: nome_bonito(" ".join(str(v["supervisor_erp"] or "").split()))
                    for v in vend.values() if v["supervisor"]}
        curtos = {s: _primeiro_nome(n) for s, n in inteiros.items()}
        repetidos = {n for n in curtos.values() if list(curtos.values()).count(n) > 1}
        nomes = {s: (inteiros[s] if n in repetidos or not n else n) or f"Supervisor {s}" for s, n in curtos.items()}
        nomes[0] = "Sem supervisor"
        return nomes

    @staticmethod
    def _recorte(regras, vend: dict[int, dict], permitidos: set[int] | None, equipes: set[str] | None) -> dict[int, str]:
        """{vendedor: região} do que o usuário vê, como nas Devoluções; a conta OCULTO só entra para quem não tem
        limite (região Terceirizados, a dos sem equipe)."""
        sem_limite = permitidos is None and equipes is None
        saida = {}
        for vid in vend:
            g = regras.grupo_conhecido(vid)
            if g == "OCULTO" and not sem_limite:
                continue
            if equipes is not None and g not in equipes:
                continue
            if permitidos is not None and vid not in permitidos:
                continue
            saida[vid] = regiao_do_grupo(g)
        return saida

    def _com_movimento(self, hoje: dt.date) -> set[int]:
        """Os vendedores com cliente da carteira que tem título em aberto ou emitido nos últimos 12 meses."""
        return {v for (v,) in self.calc.cache.consulta(
            "SELECT DISTINCT COALESCE(c.id_vendedor, 0) FROM titulos_receber t LEFT JOIN clientes c ON c.id = t.id_cliente "
            f"WHERE t.quitado = 0 OR (t.emissao > {_dia(hoje)} - {JANELA} AND t.emissao <= {_dia(hoje)})")}

    # --- consultas ----------------------------------------------------------------------------
    def _abertas(self, ids: list[int], hoje: dt.date) -> list[Aberta]:
        """As parcelas em aberto das carteiras de ids, com o que falta pagar."""
        if self.modo() == "parcelas":
            de = "n.de"
            junta = (" LEFT JOIN (SELECT id_titulo, COUNT(*) AS de FROM parcelas_receber WHERE id_titulo IN "
                     "(SELECT id_titulo FROM parcelas_receber WHERE quitado = 0) GROUP BY 1) n ON n.id_titulo = b.id_titulo")
        else:
            de, junta = "CAST(NULL AS INTEGER)", ""
        return [Aberta(*r) for r in self.calc.cache.consulta(
            f"WITH b AS ({self._base()}) SELECT b.id_parcela, b.id_titulo, b.numero, {de}, b.id_cliente, "
            "b.vendedor_titulo, b.emissao, b.vencimento, b.vencimento_anterior, b.valor, b.saldo, b.prazo, b.nota, b.resp, "
            f"date_diff('day', b.vencimento, {_dia(hoje)}) FROM b{junta} "
            f"WHERE b.aberta AND b.saldo > 0.005 AND b.resp IN (SELECT unnest({_ints(ids)}))")]

    def _fotos(self, ids: list[int], dias: list[dt.date]) -> dict[dt.date, dict]:
        """A inadimplência e o total em aberto em cada dia, refeitos pelas datas (ver o cabeçalho)."""
        if not dias:
            return {}
        lista = "[" + ", ".join(_dia(d) for d in dias) + "]"
        vencida = f"b.vencimento < d.dia - {TOLERANCIA}"
        linhas = self.calc.cache.consulta(
            f"WITH b AS ({self._base()}), dias AS (SELECT unnest({lista}) AS dia) "
            f"SELECT d.dia, COALESCE(SUM(b.v) FILTER (WHERE {vencida}), 0), COUNT(*) FILTER (WHERE {vencida}), "
            f"COUNT(DISTINCT b.id_cliente) FILTER (WHERE {vencida}), COALESCE(SUM(b.v), 0) "
            "FROM dias d JOIN (SELECT emissao, vencimento, quitacao, aberta, id_cliente, "
            "CASE WHEN aberta THEN saldo ELSE valor END AS v FROM b "
            f"WHERE resp IN (SELECT unnest({_ints(ids)})) AND (NOT aberta OR saldo > 0.005)) b "
            "ON b.emissao <= d.dia AND (b.aberta OR b.quitacao > d.dia) GROUP BY 1")
        achadas = {d: {"inadimplente": v, "parcelas": n, "clientes": c, "em_aberto": a} for d, v, n, c, a in linhas}
        vazio = {"inadimplente": 0.0, "parcelas": 0, "clientes": 0, "em_aberto": 0.0}
        return {d: achadas.get(d, dict(vazio)) for d in dias}

    def _vendas_12m(self, ids: list[int], dias: list[dt.date]) -> dict[dt.date, float]:
        """As vendas a prazo dos 365 dias até cada dia: o total dos títulos emitidos, pela carteira de hoje."""
        if not dias:
            return {}
        lista = "[" + ", ".join(_dia(d) for d in dias) + "]"
        achadas = dict(self.calc.cache.consulta(
            f"WITH dias AS (SELECT unnest({lista}) AS dia) SELECT d.dia, SUM(t.total) FROM dias d "
            f"JOIN titulos_receber t ON t.emissao > d.dia - {JANELA} AND t.emissao <= d.dia "
            "LEFT JOIN clientes c ON c.id = t.id_cliente "
            f"WHERE COALESCE(c.id_vendedor, 0) IN (SELECT unnest({_ints(ids)})) GROUP BY 1"))
        return {d: float(achadas.get(d) or 0) for d in dias}

    def _info_clientes(self, ids) -> dict[int, dict]:
        """O cadastro de cada cliente: nome como no ERP, cidade, área, limite e bloqueio (None sem a tabela)."""
        if not ids:
            return {}
        sem_bloqueio = self.calc.cache.sem_bloqueio
        bloqueio = ("CAST(NULL AS BOOLEAN), CAST(NULL AS DATE)", "") if sem_bloqueio else (
            "COALESCE(q.bloqueado, FALSE), q.data", " LEFT JOIN clientes_bloqueio q ON q.id = c.id")
        return {c: {"nome": nome_erp(n), "cidade": " ".join(str(cid or "").split()) or None, "uf": uf or None,
                    "area": " ".join(str(area or "").split()) or None, "limite": float(lim or 0),
                    "bloqueado": bloq, "bloqueado_em": _iso(quando) if bloq else None}
                for c, n, cid, uf, area, lim, bloq, quando in self.calc.cache.consulta(
                    f"SELECT c.id, c.nome, d.cidade, d.uf, d.area, k.limite, {bloqueio[0]} FROM clientes c "
                    "LEFT JOIN clientes_detalhes d ON d.id = c.id LEFT JOIN clientes_credito k ON k.id = c.id"
                    f"{bloqueio[1]} WHERE c.id IN (SELECT unnest({_ints(ids)}))")}

    def _historico(self, ids, hoje: dt.date) -> dict[int, dict]:
        """De cada cliente: o último pagamento e os atrasos de mais de 7 dias dos últimos 12 meses (pelo dia em que a
        parcela completou 8 dias de atraso), em parcelas e em meses diferentes."""
        if not ids:
            return {}
        h = _dia(hoje)
        atrasou = (f"vencimento + {TOLERANCIA + 1} > {h} - {JANELA} AND vencimento + {TOLERANCIA + 1} <= {h} "
                   f"AND (aberta OR quitacao > vencimento + {TOLERANCIA})")
        return {c: {"ultima_quitacao": q, "atrasos_12m": n, "meses_com_atraso": m}
                for c, q, n, m in self.calc.cache.consulta(
                    f"WITH b AS ({self._base()}) SELECT id_cliente, MAX(quitacao) FILTER (WHERE NOT aberta AND quitacao <= {h}), "
                    f"COUNT(*) FILTER (WHERE {atrasou}), "
                    f"COUNT(DISTINCT date_trunc('month', vencimento + {TOLERANCIA + 1})) FILTER (WHERE {atrasou}) "
                    f"FROM b WHERE id_cliente IN (SELECT unnest({_ints(ids)})) GROUP BY 1")}

    def _ultimas_compras(self, ids, hoje: dt.date) -> dict[int, dt.date]:
        """A última venda de cada cliente (à vista inclusive); antes do início das vendas no cache, o último título."""
        if not ids:
            return {}
        consulta, lista = self.calc.cache.consulta, f"(SELECT unnest({_ints(ids)}))"
        compras = dict(consulta("SELECT id_cliente, MAX(emissao) FROM titulos_receber "
                                f"WHERE id_cliente IN {lista} AND emissao <= {_dia(hoje)} GROUP BY 1"))
        for c, d in consulta("SELECT id_cliente, MAX(data) FROM vendas_clientes WHERE tipocliente = 'CLIENTE' "
                             f"AND id_cliente IN {lista} AND data <= {_dia(hoje)} GROUP BY 1"):
            if d and (c not in compras or compras[c] is None or d > compras[c]):
                compras[c] = d
        return compras

    def _vendas_a_inadimplentes(self, ids: list[int], hoje: dt.date) -> dict[int, dict]:
        """{cliente: títulos e valor} das vendas a prazo dos últimos 90 dias feitas quando o cliente já tinha outra
        parcela vencida há mais de 7 dias e não paga."""
        h = _dia(hoje)
        return {c: {"titulos": n, "valor": float(v or 0), "ultima": _iso(u)} for c, n, v, u in self.calc.cache.consulta(
            f"WITH b AS ({self._base()}), novos AS (SELECT t.id, t.id_cliente, t.emissao, t.total FROM titulos_receber t "
            f"LEFT JOIN clientes c ON c.id = t.id_cliente WHERE t.emissao > {h} - {DIAS_VENDA_ALERTA} AND t.emissao <= {h} "
            f"AND COALESCE(c.id_vendedor, 0) IN (SELECT unnest({_ints(ids)}))) "
            "SELECT n.id_cliente, COUNT(*), SUM(n.total), MAX(n.emissao) FROM novos n WHERE EXISTS ("
            "SELECT 1 FROM b o WHERE o.id_cliente = n.id_cliente AND o.id_titulo <> n.id "
            f"AND o.vencimento < n.emissao - {TOLERANCIA} AND (o.aberta OR o.quitacao > n.emissao)) GROUP BY 1")}

    # --- a página -------------------------------------------------------------------------------
    def calcular(self, aba: str | None = None, regiao: str | None = None, supervisor: str | int | None = None,
                 vendedores: list[int] | None = None, permitidos: set[int] | None = None,
                 equipes: set[str] | None = None) -> dict:
        """aba: geral, cobranca, vendedores ou pagamento (vazio = geral); regiao: BA, ES ou TERC (vazio = todas);
        supervisor: o id do supervisor no ERP (0 = sem supervisor; vazio = todos); vendedores: ids (vazio = todos).
        permitidos/equipes: o que o usuário vê (None = sem limite), como nas Devoluções."""
        aba = aba or "geral"
        if aba not in ABAS:
            raise ValueError(f"aba desconhecida: {aba}")
        regiao = regiao or None
        if regiao and regiao not in REGIOES:
            raise ValueError(f"região desconhecida: {regiao}")
        if supervisor in (None, ""):
            supervisor = None
        else:
            try:
                supervisor = int(supervisor)
            except (TypeError, ValueError):
                raise ValueError("supervisor inválido") from None
        regras = self.calc.regras()
        regioes = Devolucoes.regioes(equipes, permitidos, regras)
        if regiao and regiao not in regioes:
            raise PermissionError("seu acesso não inclui esta região")
        self._conferir()
        hoje = self.hoje()
        vend = self._vendedores()
        nomes_sup = self._nomes_supervisores(vend)
        ativos = self._com_movimento(hoje)
        do_acesso = self._recorte(regras, vend, permitidos, equipes)
        da_regiao = {v: r for v, r in do_acesso.items() if not regiao or r == regiao}
        supervisores = sorted({vend[v]["supervisor"] for v in da_regiao if v in ativos},
                              key=lambda s: (s == 0, nomes_sup.get(s, "").upper()))
        if supervisor is not None and supervisor not in supervisores:
            raise ValueError("este supervisor não tem clientes no recorte escolhido")
        do_supervisor = {v: r for v, r in da_regiao.items() if supervisor is None or vend[v]["supervisor"] == supervisor}
        escolhidos = {int(v) for v in vendedores} if vendedores else None
        recorte = {v: r for v, r in do_supervisor.items() if not escolhidos or v in escolhidos}
        ctx = {"hoje": hoje, "ids": sorted(recorte), "regiao": recorte, "vend": vend, "sup": nomes_sup}
        corpo = getattr(self, f"_aba_{aba}")(ctx)
        ordem = {r: k for k, r in enumerate(REGIOES)}
        comum = {
            "aba": aba,
            "hoje": hoje.isoformat(),
            "data_ref": self.calc.cache.data_ref().isoformat(),
            "tolerancia": TOLERANCIA,
            "modo": self.modo(),
            "regiao": regiao,
            "regioes": [{"id": r, "nome": NOME_REGIAO[r]} for r in regioes],
            "supervisor": supervisor,
            "supervisores": [{"id": s, "nome": nomes_sup.get(s, f"Supervisor {s}")} for s in supervisores],
            "vendedores": sorted(escolhidos) if escolhidos else [],
            "vendedores_filtro": sorted(
                ({"id": v, "nome": vend[v]["nome"], "regiao": r} for v, r in do_supervisor.items() if v in ativos),
                key=lambda v: (ordem[v["regiao"]], v["nome"].upper())),
            "avisos": self._avisos(ctx, corpo.pop("_avisos", [])),
        }
        # o que é da aba não pode ter o nome de um filtro da página (a tela leria a tabela no lugar do filtro)
        assert not set(comum) & set(corpo), f"chaves repetidas na aba {aba}: {set(comum) & set(corpo)}"
        return _arredondar({**comum, **corpo})

    def _avisos(self, ctx: dict, da_aba: list[str]) -> list[str]:
        cache = self.calc.cache
        avisos = []
        if cache.sem_parcelas_detalhe:
            if cache.info.get("parcelas_detalhe_erro"):
                avisos.append("Não deu para ler as parcelas uma a uma no banco do ERP; o computador da empresa tenta de "
                              "novo na próxima cópia do banco. Até lá, cada título conta pelo vencimento da última "
                              "parcela, e o prazo, a nota, os juros e os abatimentos ficam de fora.")
            else:
                avisos.append("As parcelas uma a uma ainda não chegaram do computador da empresa: até a próxima "
                              "atualização, cada título conta pelo vencimento da última parcela, e o prazo, a nota, os "
                              "juros e os abatimentos ficam de fora.")
        return avisos + da_aba

    def _resumo_abertas(self, abertas: list[Aberta]) -> dict:
        """Os números de hoje de um conjunto de parcelas em aberto."""
        inad = [a for a in abertas if a.dias > TOLERANCIA]
        return {"inadimplente": sum(a.saldo for a in inad), "parcelas": len(inad),
                "clientes": len({a.cliente for a in inad}), "em_aberto": sum(a.saldo for a in abertas)}

    @staticmethod
    def _ponto(dia: dt.date, foto: dict, vendas: float) -> dict:
        return {"dia": dia.isoformat(), **foto, "vendas_12m": vendas,
                "pct_vendas": _div(foto["inadimplente"], vendas), "pct_aberto": _div(foto["inadimplente"], foto["em_aberto"])}

    # --- aba Visão geral ------------------------------------------------------------------------
    def _aba_geral(self, ctx: dict) -> dict:
        hoje, ids = ctx["hoje"], ctx["ids"]
        abertas = self._abertas(ids, hoje)
        fins = fins_de_mes(hoje, MESES_EVOLUCAO)
        fotos = self._fotos(ids, fins)
        vendas = self._vendas_12m(ids, [*fins, hoje])
        atual = self._ponto(hoje, self._resumo_abertas(abertas), vendas[hoje])
        pontos = [self._ponto(d, fotos[d], vendas[d]) for d in fins]
        ultimos = pontos[-MESES_MEDIA:]
        com_pct = [p["pct_vendas"] for p in ultimos if p["pct_vendas"] is not None]
        media = {"meses": len(ultimos),
                 "inadimplente": _div(sum(p["inadimplente"] for p in ultimos), len(ultimos)),
                 "clientes": _div(sum(p["clientes"] for p in ultimos), len(ultimos)),
                 "pct_vendas": _div(sum(com_pct), len(com_pct)),
                 "pct_aberto": _div(sum(p["pct_aberto"] or 0 for p in ultimos), len(ultimos))}

        def grupo(parcelas):
            return {"valor": sum(a.saldo for a in parcelas), "parcelas": len(parcelas),
                    "clientes": len({a.cliente for a in parcelas})}
        por_situacao = defaultdict(list)
        por_faixa = defaultdict(list)
        for a in abertas:
            por_situacao[situacao_aberta(a.dias)].append(a)
            if a.dias > TOLERANCIA:
                por_faixa[faixa_de(a.dias)].append(a)
        total = atual["inadimplente"]
        faixas = [{"id": id_faixa(f), "nome": nome_faixa(f), **grupo(por_faixa[id_faixa(f)]),
                   "pct": _div(grupo(por_faixa[id_faixa(f)])["valor"], total)} for f in FAIXAS]
        muito_antigas = [a for a in abertas if a.dias > DIAS_MUITO_ANTIGO]
        absurdas = [a for a in abertas if a.dias < -DIAS_PRAZO_ABSURDO]
        avisos = []
        if absurdas:
            n = len(absurdas)
            um, varios = ("título", "títulos") if self.modo() == "titulos" else ("parcela", "parcelas")
            avisos.append(f"Há {n} {um if n == 1 else varios} em aberto com o vencimento a mais de 2 anos de hoje (data "
                          f"digitada errada no ERP), que {'conta' if n == 1 else 'contam'} como a vencer.")
        return {
            "cartoes": {"hoje": atual, "anterior": pontos[-1] if pontos else None, "media": media},
            "composicao": [{"id": s, "nome": n, **grupo(por_situacao[s])}
                           for s, n in (("a_vencer", "A vencer"), ("vencido", "Vencido de 1 a 7 dias"),
                                        ("inadimplente", "Inadimplente"))],
            "faixas": faixas,
            "muito_antigo": {"dias": DIAS_MUITO_ANTIGO, **grupo(muito_antigas)},
            "evolucao": [{"mes": _mes(indice(d)), **p} for d, p in zip(fins, pontos)],
            "entradas": self._entradas(ids, hoje),
            "_avisos": avisos,
        }

    def _entradas(self, ids: list[int], hoje: dt.date) -> list[dict]:
        """Por mês: as parcelas que completaram 8 dias de atraso (entraram na inadimplência), quanto disso já foi pago
        e quanto segue em aberto."""
        atual = indice(hoje)
        meses = list(range(atual - MESES_FLUXO, atual + 1))
        entrada = f"vencimento + {TOLERANCIA + 1}"
        achados = {indice(m): (float(e or 0), n, c, float(s or 0)) for m, e, n, c, s in self.calc.cache.consulta(
            f"WITH b AS ({self._base()}) SELECT CAST(date_trunc('month', {entrada}) AS DATE), SUM(valor), COUNT(*), "
            "COUNT(DISTINCT id_cliente), COALESCE(SUM(saldo) FILTER (WHERE aberta), 0) FROM b "
            f"WHERE {entrada} BETWEEN {_dia(_inicio(meses[0]))} AND {_dia(hoje)} "
            f"AND (aberta OR quitacao > vencimento + {TOLERANCIA}) AND resp IN (SELECT unnest({_ints(ids)})) GROUP BY 1")}
        saida = []
        for i in meses:
            entrou, parcelas, clientes, segue = achados.get(i, (0.0, 0, 0, 0.0))
            saida.append({"mes": _mes(i), "entrou": entrou, "parcelas": parcelas, "clientes": clientes,
                          "regularizado": max(entrou - segue, 0.0), "segue": segue, "parcial": i == atual})
        return saida

    # --- aba Lista de cobrança ------------------------------------------------------------------
    def _aba_cobranca(self, ctx: dict) -> dict:
        hoje, ids, vend, sup = ctx["hoje"], ctx["ids"], ctx["vend"], ctx["sup"]
        por_cliente: dict[int, list[Aberta]] = defaultdict(list)
        for a in self._abertas(ids, hoje):
            por_cliente[a.cliente].append(a)
        devedores = {c: ps for c, ps in por_cliente.items() if any(a.dias > TOLERANCIA for a in ps)}
        clientes = sorted(devedores)
        info = self._info_clientes(clientes)
        historico = self._historico(clientes, hoje)
        compras = self._ultimas_compras(clientes, hoje)
        vendeu = self._vendas_a_inadimplentes(ids, hoje)
        sem_bloqueio = self.calc.cache.sem_bloqueio
        itens = []
        for c in clientes:
            ps = sorted(devedores[c], key=lambda a: (a.vencimento, a.titulo, a.numero or 0))
            inad = [a for a in ps if a.dias > TOLERANCIA]
            cad = info.get(c) or {"nome": f"Cliente {c}", "cidade": None, "uf": None, "area": None, "limite": 0.0,
                                  "bloqueado": None, "bloqueado_em": None}
            h = historico.get(c) or {"ultima_quitacao": None, "atrasos_12m": 0, "meses_com_atraso": 0}
            resp, dias, em_aberto = ps[0].resp, max(a.dias for a in inad), sum(a.saldo for a in ps)
            limite = cad["limite"] if cad["limite"] > 0 else None
            alertas = [k for k, vale in (
                ("vendeu", c in vendeu),
                ("sem_bloqueio", not sem_bloqueio and dias > DIAS_SEM_BLOQUEIO and not cad["bloqueado"]),
                ("acima_limite", limite is not None and em_aberto > limite + 0.005),
                ("reincidente", h["meses_com_atraso"] >= MESES_REINCIDENTE),
                ("antigo", dias > DIAS_ANTIGO)) if vale]
            itens.append({
                "id": c, "nome": cad["nome"], "cidade": cad["cidade"], "uf": cad["uf"], "area": cad["area"],
                "vendedor": {"id": resp, "nome": vend[resp]["nome"] if resp in vend else self._nome_vendedor({}, resp)},
                "supervisor": sup.get(vend[resp]["supervisor"] if resp in vend else 0, "Sem supervisor"),
                "regiao": ctx["regiao"].get(resp),
                "vendido_por_outro": any(a.vendedor_titulo != resp for a in inad),
                "inadimplente": sum(a.saldo for a in inad), "parcelas": len(inad), "dias": dias, "faixa": faixa_de(dias),
                "em_aberto": em_aberto, "limite": limite, "pct_limite": _div(em_aberto, limite),
                "bloqueado": cad["bloqueado"], "bloqueado_em": cad["bloqueado_em"],
                "ultima_compra": _iso(compras.get(c)), "ultima_quitacao": _iso(h["ultima_quitacao"]),
                "atrasos_12m": h["atrasos_12m"], "meses_com_atraso": h["meses_com_atraso"],
                "vendeu": vendeu.get(c), "alertas": alertas,
                "abertas": [{
                    "nota": a.nota, "numero": a.numero, "de": a.de, "emissao": _iso(a.emissao),
                    "vencimento": _iso(a.vencimento), "vencimento_anterior": _iso(a.vencimento_anterior), "dias": a.dias,
                    "situacao": situacao_aberta(a.dias), "valor": a.valor, "saldo": a.saldo,
                    "prazo": nome_prazo(a.prazo) if a.prazo else None} for a in ps],
            })
        itens.sort(key=lambda x: (-x["inadimplente"], x["nome"]))
        resumo = []
        for k, nome, descricao in alertas_da_lista(self.modo()):
            if k == "sem_bloqueio" and sem_bloqueio:
                continue
            dele = [x for x in itens if k in x["alertas"]]
            linha = {"id": k, "nome": nome, "descricao": descricao, "clientes": len(dele),
                     "valor": sum(x["inadimplente"] for x in dele)}
            if k == "vendeu":  # o total do recorte, com quem já pagou depois
                linha["vendas"] = {"dias": DIAS_VENDA_ALERTA, "clientes": len(vendeu),
                                   "titulos": sum(v["titulos"] for v in vendeu.values()),
                                   "valor": sum(v["valor"] for v in vendeu.values())}
            resumo.append(linha)
        avisos = []
        if sem_bloqueio:
            avisos.append("O bloqueio dos clientes no ERP ainda não chegou do computador da empresa: a coluna e o alerta "
                          "de bloqueio aparecem depois da próxima atualização.")
        return {
            "itens": itens,
            "total": {"inadimplente": sum(x["inadimplente"] for x in itens), "clientes": len(itens),
                      "parcelas": sum(x["parcelas"] for x in itens), "em_aberto": sum(x["em_aberto"] for x in itens)},
            "concentracao": concentracao([x["inadimplente"] for x in itens]),
            "alertas": resumo,
            "faixas": [{"id": id_faixa(f), "nome": nome_faixa(f)} for f in FAIXAS],
            "_avisos": avisos,
        }

    # --- aba Vendedores e supervisores ----------------------------------------------------------
    def _aba_vendedores(self, ctx: dict) -> dict:
        hoje, ids, vend, sup = ctx["hoje"], ctx["ids"], ctx["vend"], ctx["sup"]
        consulta, h, lista = self.calc.cache.consulta, _dia(hoje), f"(SELECT unnest({_ints(ids)}))"
        cadastro = {c: (v, " ".join(str(cid or "").split()) or None, uf or None, " ".join(str(area or "").split()) or None)
                    for c, v, cid, uf, area in consulta(
                        "SELECT c.id, COALESCE(c.id_vendedor, 0), d.cidade, d.uf, d.area FROM clientes c "
                        f"LEFT JOIN clientes_detalhes d ON d.id = c.id WHERE COALESCE(c.id_vendedor, 0) IN {lista}")}
        abertas = self._abertas(ids, hoje)
        vendas = dict(consulta(
            "SELECT t.id_cliente, SUM(t.total) FROM titulos_receber t LEFT JOIN clientes c ON c.id = t.id_cliente "
            f"WHERE t.emissao > {h} - {JANELA} AND t.emissao <= {h} AND COALESCE(c.id_vendedor, 0) IN {lista} GROUP BY 1"))
        # Pontualidade: do valor que venceu nos 12 meses até mais de 7 dias atrás (a parcela ainda na tolerância fica de
        # fora), a parte paga até 7 dias depois do vencimento.
        venceu = f"vencimento >= {h} - {JANELA + TOLERANCIA} AND vencimento < {h} - {TOLERANCIA}"
        em_dia = f"NOT aberta AND quitacao <= vencimento + {TOLERANCIA}"
        pontual = {c: (float(v or 0), float(d or 0)) for c, v, d in consulta(
            f"WITH b AS ({self._base()}) SELECT id_cliente, SUM(valor), COALESCE(SUM(valor) FILTER (WHERE {em_dia}), 0) "
            f"FROM b WHERE {venceu} AND resp IN {lista} GROUP BY 1")}

        def vazio():
            return {"inadimplente": 0.0, "parcelas": 0, "devedores": set(), "em_aberto": 0.0, "vendas_12m": 0.0,
                    "venceu": 0.0, "em_dia": 0.0}

        def cidade_de(c):
            _, cid, uf, _ = cadastro.get(c, (0, None, None, None))
            return "/".join(p for p in (cid, uf) if p) or "Sem cidade no cadastro"
        cortes = {
            "vendedores": lambda c, resp: resp,
            "supervisores": lambda c, resp: vend[resp]["supervisor"] if resp in vend else 0,
            "cidades": lambda c, resp: cidade_de(c),
            "areas": lambda c, resp: cadastro.get(c, (0, None, None, None))[3] or "Sem área no cadastro",
        }
        soma = {k: defaultdict(vazio) for k in cortes}
        resp_de = {c: v for c, (v, *_r) in cadastro.items()}

        def somar(c, resp, campo, valor):
            for k, chave in cortes.items():
                soma[k][chave(c, resp)][campo] += valor
        for a in abertas:
            somar(a.cliente, a.resp, "em_aberto", a.saldo)
            if a.dias > TOLERANCIA:
                somar(a.cliente, a.resp, "inadimplente", a.saldo)
                somar(a.cliente, a.resp, "parcelas", 1)
                for k, chave in cortes.items():
                    soma[k][chave(a.cliente, a.resp)]["devedores"].add(a.cliente)
        for c, v in vendas.items():
            somar(c, resp_de.get(c, 0), "vendas_12m", float(v or 0))
        for c, (v, d) in pontual.items():
            somar(c, resp_de.get(c, 0), "venceu", v)
            somar(c, resp_de.get(c, 0), "em_dia", d)

        def linha(chave, nome, x, **mais):
            return {"id": chave, "nome": nome, "inadimplente": x["inadimplente"], "parcelas": x["parcelas"],
                    "clientes": len(x["devedores"]), "em_aberto": x["em_aberto"], "vendas_12m": x["vendas_12m"],
                    "pct_vendas": _div(x["inadimplente"], x["vendas_12m"]),
                    "pontualidade": _div(x["em_dia"], x["venceu"]), **mais}

        def com_numero(x):
            return x["em_aberto"] > 0.005 or x["vendas_12m"] > 0.005 or x["venceu"] > 0.005

        def ordenar(linhas):
            return sorted(linhas, key=lambda x: (-x["inadimplente"], -x["em_aberto"], str(x["nome"]).upper()))
        total = vazio()
        for x in soma["vendedores"].values():
            for campo in ("inadimplente", "parcelas", "em_aberto", "vendas_12m", "venceu", "em_dia"):
                total[campo] += x[campo]
            total["devedores"] |= x["devedores"]
        # as chaves levam "por_": "supervisores" e "vendedores" já são os filtros da página
        return {
            "total": linha(None, "Total", total),
            "por_supervisor": ordenar(linha(s, sup.get(s, f"Supervisor {s}"), x)
                                      for s, x in soma["supervisores"].items() if com_numero(x)),
            "por_vendedor": ordenar(linha(v, vend[v]["nome"] if v in vend else self._nome_vendedor({}, v), x,
                                          regiao=ctx["regiao"].get(v),
                                          supervisor=sup.get(vend[v]["supervisor"] if v in vend else 0, "Sem supervisor"))
                                    for v, x in soma["vendedores"].items() if com_numero(x)),
            "por_cidade": ordenar(linha(n, n, x) for n, x in soma["cidades"].items() if com_numero(x)),
            "por_area": ordenar(linha(n, n, x) for n, x in soma["areas"].items() if com_numero(x)),
            "por_prazo": self._por_prazo(ids, hoje, abertas, venceu, em_dia),
        }

    def _por_prazo(self, ids: list[int], hoje: dt.date, abertas: list[Aberta], venceu: str, em_dia: str) -> list | None:
        """A mesma tabela pelo prazo combinado no título (None sem as parcelas uma a uma: o prazo não veio)."""
        if self.modo() != "parcelas":
            return None
        consulta, h, lista = self.calc.cache.consulta, _dia(hoje), f"(SELECT unnest({_ints(ids)}))"
        soma = defaultdict(lambda: {"inadimplente": 0.0, "parcelas": 0, "devedores": set(), "em_aberto": 0.0,
                                    "vendas_12m": 0.0, "venceu": 0.0, "em_dia": 0.0})
        for a in abertas:
            x = soma[a.prazo]
            x["em_aberto"] += a.saldo
            if a.dias > TOLERANCIA:
                x["inadimplente"] += a.saldo
                x["parcelas"] += 1
                x["devedores"].add(a.cliente)
        for prazo, v in consulta(
                "SELECT d.prazo, SUM(t.total) FROM titulos_receber t LEFT JOIN titulos_detalhes d ON d.id = t.id "
                f"LEFT JOIN clientes c ON c.id = t.id_cliente WHERE t.emissao > {h} - {JANELA} AND t.emissao <= {h} "
                f"AND COALESCE(c.id_vendedor, 0) IN {lista} GROUP BY 1"):
            soma[prazo]["vendas_12m"] += float(v or 0)
        for prazo, v, d in consulta(
                f"WITH b AS ({self._base()}) SELECT prazo, SUM(valor), COALESCE(SUM(valor) FILTER (WHERE {em_dia}), 0) "
                f"FROM b WHERE {venceu} AND resp IN {lista} GROUP BY 1"):
            soma[prazo]["venceu"] += float(v or 0)
            soma[prazo]["em_dia"] += float(d or 0)
        # dias: o último dia do prazo ("14 e 21 dias" = 21), para ordenar; parcelado: o prazo tem mais de um vencimento
        return [{"id": nome_prazo(p), "nome": nome_prazo(p), "dias": (dias_prazo(p) or [None])[-1],
                 "parcelado": len(dias_prazo(p) or []) > 1, "inadimplente": x["inadimplente"], "parcelas": x["parcelas"],
                 "clientes": len(x["devedores"]), "em_aberto": x["em_aberto"], "vendas_12m": x["vendas_12m"],
                 "pct_vendas": _div(x["inadimplente"], x["vendas_12m"]), "pontualidade": _div(x["em_dia"], x["venceu"])}
                for p, x in sorted(soma.items(), key=lambda kv: _ordem_prazo(kv[0]))
                if x["em_aberto"] > 0.005 or x["vendas_12m"] > 0.005 or x["venceu"] > 0.005]

    # --- aba Comportamento de pagamento ---------------------------------------------------------
    def _aba_pagamento(self, ctx: dict) -> dict:
        hoje, ids = ctx["hoje"], ctx["ids"]
        consulta, h, lista, base = self.calc.cache.consulta, _dia(hoje), f"(SELECT unnest({_ints(ids)}))", self._base()
        atual = indice(hoje)
        meses = list(range(atual - MESES_FLUXO, atual + 1))
        de = _dia(_inicio(meses[0]))
        # Por mês de vencimento: quanto do valor foi pago até o vencimento, até 7, 30 e 60 dias depois, mais tarde, e o
        # que segue em aberto (a parcela em aberto entra pelo valor inteiro, para as partes somarem o total).
        pago = "NOT aberta AND quitacao"
        vencimento = {indice(m): [float(x or 0) for x in r] for m, *r in consulta(
            f"WITH b AS ({base}) SELECT CAST(date_trunc('month', vencimento) AS DATE), SUM(valor), "
            f"SUM(valor) FILTER (WHERE {pago} <= vencimento), "
            f"SUM(valor) FILTER (WHERE {pago} > vencimento AND quitacao <= vencimento + 7), "
            f"SUM(valor) FILTER (WHERE {pago} > vencimento + 7 AND quitacao <= vencimento + 30), "
            f"SUM(valor) FILTER (WHERE {pago} > vencimento + 30 AND quitacao <= vencimento + 60), "
            f"SUM(valor) FILTER (WHERE {pago} > vencimento + 60), SUM(valor) FILTER (WHERE aberta) "
            f"FROM b WHERE vencimento BETWEEN {de} AND {h} AND resp IN {lista} GROUP BY 1")}
        chaves = ("total", "ate_vencimento", "ate_7", "ate_30", "ate_60", "depois_60", "em_aberto")
        por_vencimento = []
        for i in meses:
            v = dict(zip(chaves, vencimento.get(i, [0.0] * len(chaves))))
            por_vencimento.append({"mes": _mes(i), **v, "parcial": i == atual,
                                   "completo": (hoje - _fim(i)).days >= 60})
        # De cada R$ 100 que venceram nos 12 meses (há mais de N dias, para dar tempo de passar), quanto passou de N dias.
        passos = "[" + ", ".join(str(n) for n in PASSOS) + "]"
        de_cada_100 = [{"dias": n, "venceu": float(v or 0), "passou": float(p or 0), "por_100": _div(100 * float(p or 0), v)}
                       for n, v, p in consulta(
                           f"WITH b AS ({base}) SELECT n.dias, SUM(b.valor), "
                           "COALESCE(SUM(b.valor) FILTER (WHERE b.aberta OR b.quitacao > b.vencimento + n.dias), 0) "
                           f"FROM b, (SELECT unnest({passos}) AS dias) n WHERE b.vencimento >= {h} - {JANELA} - n.dias "
                           f"AND b.vencimento < {h} - n.dias AND b.resp IN {lista} GROUP BY 1 ORDER BY 1")]
        # Por mês de pagamento: os prazos ponderados pelo valor (a parcela com data digitada errada fica de fora), o
        # atraso médio das pagas com mais de 7 dias, os juros recebidos e os abatimentos dados.
        atrasada = f"quitacao > vencimento + {TOLERANCIA}"
        quitacao = {indice(m): r for m, *r in consulta(
            f"WITH b AS ({base}) SELECT CAST(date_trunc('month', quitacao) AS DATE), SUM(valor), COUNT(*), "
            "SUM(valor * GREATEST(date_diff('day', emissao, vencimento), 0)) / NULLIF(SUM(valor), 0), "
            "SUM(valor * GREATEST(date_diff('day', emissao, quitacao), 0)) / NULLIF(SUM(valor), 0), "
            f"AVG(date_diff('day', vencimento, quitacao)) FILTER (WHERE {atrasada}), COUNT(*) FILTER (WHERE {atrasada}), "
            f"COALESCE(SUM(valor) FILTER (WHERE {atrasada}), 0), SUM(juros), COUNT(*) FILTER (WHERE juros > 0.005), "
            "SUM(abatimento), COUNT(*) FILTER (WHERE abatimento > 0.005) "
            f"FROM b WHERE NOT aberta AND quitacao BETWEEN {de} AND {h} AND emissao <= {h} "
            f"AND abs(date_diff('day', emissao, vencimento)) <= {DIAS_PRAZO_ABSURDO} AND resp IN {lista} GROUP BY 1")}
        com_extras = self.modo() == "parcelas"
        por_quitacao = []
        for i in meses:
            r = quitacao.get(i)
            por_quitacao.append({
                "mes": _mes(i), "parcial": i == atual,
                "recebido": float(r[0] or 0) if r else 0.0, "parcelas": r[1] if r else 0,
                "prazo_combinado": float(r[2]) if r and r[2] is not None else None,
                "prazo_real": float(r[3]) if r and r[3] is not None else None,
                "atraso_medio": float(r[4]) if r and r[4] is not None else None,
                "atrasadas": r[5] if r else 0, "valor_atrasado": float(r[6] or 0) if r else 0.0,
                "juros": (float(r[7] or 0) if r else 0.0) if com_extras else None,
                "com_juros": (r[8] if r else 0) if com_extras else None,
                "abatimento": (float(r[9] or 0) if r else 0.0) if com_extras else None,
                "com_abatimento": (r[10] if r else 0) if com_extras else None,
            })
        return {"por_vencimento": por_vencimento, "de_cada_100": de_cada_100, "por_quitacao": por_quitacao,
                "janela": JANELA}

    # --- o arquivo da lista de cobrança ---------------------------------------------------------
    def exportar(self, usuario: dict, corpo: dict, permitidos: set[int] | None = None,
                 equipes: set[str] | None = None) -> tuple[bytes, str, str]:
        """A lista de cobrança em Excel ou PDF, como está na tela: corpo = {formato (excel|pdf), itens (os ids dos
        clientes, na ordem da tela), filtros (o texto dos filtros, para o cabeçalho), regiao, supervisor, vendedores}.
        A lista é lida de novo com o acesso de quem baixa: o cliente que não está nela fica de fora. Devolve (conteúdo,
        nome do arquivo, formato)."""
        from . import arquivos
        corpo = corpo if isinstance(corpo, dict) else {}
        formato, pedidos = corpo.get("formato"), corpo.get("itens")
        if formato not in (arquivos.EXCEL, arquivos.PDF):
            raise ValueError("escolha o formato: Excel ou PDF")
        if not isinstance(pedidos, list) or not pedidos:
            raise ValueError("nenhum cliente na tabela para baixar")
        maximo = arquivos.MAX_LINHAS[formato]
        if len(pedidos) > maximo:
            raise ValueError(f"o {'PDF' if formato == arquivos.PDF else 'Excel'} vai até {maximo} clientes: filtre a lista")
        try:
            pedidos = list(dict.fromkeys(int(x) for x in pedidos if not isinstance(x, bool)))
            vendedores = [int(v) for v in (corpo.get("vendedores") or []) if not isinstance(v, bool)]
        except (TypeError, ValueError):
            raise ValueError("cliente ou vendedor inválido na lista") from None
        d = self.calcular("cobranca", corpo.get("regiao") or None, corpo.get("supervisor"), vendedores, permitidos, equipes)
        por_id = {x["id"]: x for x in d["itens"]}
        itens = [por_id[i] for i in pedidos if i in por_id]
        if not itens:
            raise ValueError("os clientes da tabela não estão mais na lista: atualize a página")
        hoje = dt.date.fromisoformat(d["hoje"])
        filtros = " ".join(str(corpo.get("filtros") or "").split())[:600]
        agora = dt.datetime.now()
        por_titulo = d["modo"] == "titulos"
        o_que = (f"Títulos em aberto vencidos há mais de {TOLERANCIA} dias, pelo vencimento da última parcela e pelo que "
                 "falta pagar do título" if por_titulo else
                 f"Parcelas em aberto vencidas há mais de {TOLERANCIA} dias, pelo que falta pagar de cada uma")
        regra = f"{o_que}. Posição de {hoje:%d/%m/%Y}, o dia da cópia do banco do ERP."
        info = " · ".join(p for p in (
            filtros or "Todos os clientes da lista",
            f"{len(itens)} {'cliente' if len(itens) == 1 else 'clientes'}",
            f"baixado em {agora:%d/%m/%Y às %H:%M} por {usuario.get('nome') or usuario.get('login') or ''}".strip()) if p)
        titulo = "Inadimplência · Lista de cobrança"
        excel = formato == arquivos.EXCEL
        colunas, linhas = _tabela_exportada(itens, excel, por_titulo)
        if excel:
            conteudo = arquivos.excel(titulo, regra, info, colunas, linhas)
        else:
            conteudo = arquivos.pdf(titulo, regra, info, "", colunas, linhas)
        return conteudo, arquivos.nome_arquivo("Inadimplência - Lista de cobrança", formato, hoje), formato


_NOME_ALERTA = {k: nome for k, nome, _ in ALERTAS}


def _data(texto: str | None) -> dt.date | None:
    return dt.date.fromisoformat(texto) if texto else None


def _tabela_exportada(itens: list[dict], excel: bool, por_titulo: bool = False) -> tuple[list[str], list[list]]:
    """As colunas e as linhas do arquivo, na ordem dos itens. O Excel separa os números (para filtrar e somar) e traz o
    código do cliente (para achar no ERP); o PDF junta o que cabe numa coluna, para ler no papel. por_titulo: as
    colunas das parcelas falam de títulos."""
    varios, antiga = ("Títulos", "do mais antigo") if por_titulo else ("Parcelas", "da mais antiga")
    if excel:
        colunas = ["Cliente", "Código do cliente", "Cidade", "Vendedor", "Supervisor", "Inadimplente (R$)",
                   f"{varios} em atraso", f"Dias {antiga}", "Total em aberto (R$)", "Limite de crédito (R$)",
                   "% do limite em uso", "Bloqueado no ERP", "Última compra", "Último pagamento",
                   f"{varios} com atraso em 12 meses", "Quantos dos 12 meses teve atraso", "Alertas"]
    else:
        colunas = ["Cliente", "Vendedor", "Inadimplente (R$)", varios, "Dias", "Total em aberto (R$)",
                   "Limite de crédito (R$)", "Bloqueado", "Última compra", "Alertas"]
    linhas = []
    for x in itens:
        cidade = "/".join(p for p in (x.get("cidade"), x.get("uf")) if p)
        vendedor = x["vendedor"]["nome"] + (" (vendido por outro vendedor)" if x.get("vendido_por_outro") else "")
        alertas = ", ".join(_NOME_ALERTA[a] for a in x["alertas"])
        pct = None if x["pct_limite"] is None else round(100 * x["pct_limite"], 1)
        if excel:
            linhas.append([
                x["nome"], x["id"], cidade, vendedor, x["supervisor"], x["inadimplente"], x["parcelas"], x["dias"],
                x["em_aberto"], x["limite"], pct, x["bloqueado"], _data(x["ultima_compra"]),
                _data(x["ultima_quitacao"]), x["atrasos_12m"], x["meses_com_atraso"], alertas])
        else:
            linhas.append([
                " · ".join(p for p in (x["nome"], cidade) if p), vendedor, x["inadimplente"], x["parcelas"], x["dias"],
                x["em_aberto"], x["limite"], x["bloqueado"], _data(x["ultima_compra"]), alertas])
    return colunas, linhas
