"""Página Reavaliação de Crédito: os números da página "Reavaliação Credito" do Power BI, por cliente.

O que entra: os títulos a receber de venda a cliente que não foram cancelados (o filtro de todas as medidas da página
no Power BI, já aplicado na extração: tabela titulos_receber do cache), de todo o histórico, mais o limite e o prazo
do cadastro (clientes_credito). As compras contam por título (o boleto inteiro, pelo valor total); o atraso, a
pontualidade e a inadimplência contam parcela a parcela (parcelas_receber), cada parcela pelo próprio vencimento, como
na página Inadimplência (decisão do usuário em 2026-12-09). Mês e ano filtram pela data de emissão do título (mês sem
ano vale para aquele mês em todos os anos), e a parcela vai junto com o título dela; o vendedor do filtro é o do
título, como no Power BI, e não o da carteira do cliente. "Hoje" é o dia da extração dos dados, para os dias de atraso
baterem com a foto deles.

Tolerância de 7 dias: a parcela paga até 7 dias depois do vencimento dela (o 7º dia inclusive) é pontual; paga do 8º
dia em diante, é quitada com atraso. A parcela em aberto só é inadimplente quando venceu há mais de 7 dias (8 ou
mais); vencida há 1 a 7 dias, é só "vencida". Dias de atraso: na quitada, quitação − vencimento; na em aberto, hoje −
vencimento (negativo = antes do vencimento). Situação de cada parcela: quitada, quitada com atraso, a vencer (0 dias
ou menos), vencida (1 a 7 dias) ou inadimplente (mais de 7 dias). Num boleto de 3 parcelas (7, 14 e 21 dias) sem nada
pago, com a 1ª vencida há 8 dias, a 2ª há 1 dia e a 3ª a vencer, a 1ª já é inadimplente, a 2ª é vencida e a 3ª é a
vencer: o boleto não espera a última parcela vencer.

Cartões (compras, ticket, pontualidade, inadimplência): contam os títulos do filtro da página (os clientes escolhidos,
o mês, o ano e o vendedor; sem filtro, todos os títulos de todo o histórico) e as parcelas deles.
- Valor total das compras = soma do valor dos títulos. Quantidade de compras = número de títulos. Ticket médio = valor
  ÷ quantidade.
- Pontualidade = parcelas quitadas até 7 dias depois do vencimento ÷ parcelas quitadas, em % (sem nenhuma quitada,
  fica vazia). Aqui não há mínimo nem janela de 12 meses: são todas as quitadas do filtro.
- Inadimplência = soma do que falta pagar (valor − já pago) das parcelas em aberto vencidas há mais de 7 dias; a
  parcela com meio centavo ou menos a pagar não entra. É a conta da página Inadimplência, com os filtros daqui.

Por título, por enquanto: sem as parcelas uma a uma no cache (o computador da empresa com o código anterior), a tabela
e os cartões contam por título, como antes: o vencimento do título (o da última parcela) e o que falta pagar dele.

Valor já pago: na parcela quitada, o valor dela (juros e abatimento não entram); na parcela em aberto, o que entrou
nela (paga em parte), até o valor da parcela. O do título é a soma das parcelas (tabela titulos_parcelas do cache, a
mesma conta). Título quitado sem parcelas no cache = pago inteiro; em aberto sem parcelas = nada pago. Saldo = valor −
valor já pago (no quitado, 0). Enquanto as parcelas não chegam do computador da empresa, só o título quitado conta
como pago, e a página avisa.

Limite já utilizado e restante: só aparecem com cliente escolhido. Limite = o do cadastro do ERP (sem limite no
cadastro, vale 0). Limite já utilizado (o "em aberto") = valor de todos os títulos em aberto do cliente − as parcelas
já pagas deles: de qualquer emissão e de qualquer vendedor, sem os filtros de mês, ano e vendedor. Limite restante =
limite − limite já utilizado (negativo = passou do limite). % do limite em uso = limite já utilizado ÷ limite (sem
limite, fica vazio). Com vários clientes (até 100), os limites, os títulos em aberto, o já pago e o restante somam, e
o % é a soma do utilizado ÷ a soma dos limites.

Tabela de títulos: uma linha por parcela (vencimento, quitação, valor, valor já pago, dias de atraso e situação da
parcela), agrupadas por boleto. O boleto de uma parcela só é uma linha, como antes; o de várias ganha uma linha de
cabeçalho com a nota, a emissão, o cliente, o vendedor, o valor total do boleto e o já pago dele, e as parcelas vêm
embaixo, na ordem (1 de 3, 2 de 3...). Dá para ordenar por qualquer coluna, em até 3 níveis (a primeira coluna manda,
as outras desempatam); sem ordem escolhida, da emissão mais recente para a mais antiga. Emissão, nota, cliente,
vendedor, valor (o total do boleto) e valor já pago (o do boleto) ordenam os boletos; vencimento, quitação, atraso e
situação ordenam as parcelas, e o boleto fica onde cai a primeira parcela dele nessa ordem (pelo atraso, da maior para
a menor, o boleto da parcela mais atrasada vem primeiro, com todas as parcelas dele). As parcelas de um boleto nunca se
separam. Mostra no máximo 500 boletos do filtro, os primeiros pela ordem escolhida; os cartões contam todos.

Acesso restrito: quem tem acesso só a alguns vendedores só encontra e abre os clientes deles (da carteira de um deles
ou com algum título de um deles). Para essa pessoa, os cartões e a tabela só contam os títulos dos vendedores do
acesso. Já o limite, o limite já utilizado, o restante e o parecer de um limite novo são sempre do cliente inteiro:
todos os títulos, de qualquer vendedor.

Duas pontualidades e duas inadimplências: o mesmo cliente pode ter números diferentes no cartão e no parecer.
- No cartão: a pontualidade e a inadimplência são parcela a parcela, das parcelas dos títulos do filtro (mês e ano de
  emissão, vendedor) e só dos vendedores do acesso de quem vê.
- No parecer: continuam por título (decisão do usuário em 2026-12-09: o parecer não mudou com a tabela). A pontualidade
  é só dos títulos emitidos nos últimos 365 dias; a inadimplência é de todos os títulos em aberto do cliente; as duas
  de qualquer vendedor, sem os filtros da página e sem o acesso.

Valor cheio e saldo: a inadimplência do parecer e o maior saldo em aberto contam o título pelo valor cheio e pelo
vencimento da última parcela, sem descontar as parcelas já pagas. A inadimplência do cartão conta só o que falta das
parcelas vencidas há mais de 7 dias. O limite já utilizado, o limite restante e o "Em aberto hoje" do parecer contam
pelo saldo do título (valor − parcelas já pagas). Num boleto de 3 parcelas de R$ 100 sem nada pago, com a 1ª vencida
há 8 dias e a última a vencer: o cartão mostra R$ 100 de inadimplência, o parecer nenhuma (o título ainda não venceu
para ele), e o limite já utilizado, R$ 300. Quando a última parcela passa dos 7 dias, o parecer conta os R$ 300.

Bloqueio no ERP: o bloqueio de hoje no cadastro do ERP (tabela clientes_bloqueio do cache: bloqueado, desde quando e a
observação; o ERP não guarda o histórico) só aparece ao lado: não muda nenhum número nem o parecer, que continua pelos
números (decisão do usuário).

Diferenças aprovadas em relação ao Power BI (nota histórica):
- a pontualidade sai em % (lá, o formato inteiro mostra 0 ou 1);
- o limite restante desconta todos os títulos em aberto do cliente, sem o filtro de mês e ano (lá, só os emitidos
  no período, e o restante parece maior do que é);
- limite, restante e prazo só com cliente escolhido (sem cliente, o Power BI soma o limite de todos e ignora o
  vendedor); com vários clientes, os limites e os títulos em aberto deles somam;
- uma parcela por linha na tabela, agrupadas por boleto, que dá para ordenar por qualquer coluna; a de preço médio
  por produto ficou de fora (a medida dela não existe mais lá);
- além do Power BI: o atraso, a pontualidade e a inadimplência do cartão parcela a parcela, o valor já pago de cada
  título (as parcelas pagas saem do que está em aberto e voltam para o limite restante) e o bloqueio de hoje no
  cadastro do ERP.

Parecer de um limite novo: quem digita o limite total que o cliente vai ter (maior que zero) recebe Indicado, Indicado
com ressalvas ou Não indicado, com os motivos (analisar). É uma regra fixa no código (sem IA: os mesmos dados dão
sempre a mesma resposta; os números dela não são configuráveis), sobre o histórico inteiro do cliente, de qualquer
vendedor, sem os filtros da página e sem olhar o bloqueio no ERP. São 6 critérios, e cada um sai ok, ressalva
("atenção") ou bloqueio.

Parecer — os últimos 12 meses: são os títulos emitidos nos 365 dias que terminam hoje (o dia da extração). Título
emitido antes disso fica de fora, mesmo que tenha sido pago dentro do período; título com emissão no futuro (data
digitada errada no ERP) também. Maior saldo em aberto = o máximo que o cliente deveu ao mesmo tempo nesses 365 dias,
pelo valor cheio dos títulos, contando o que já vinha em aberto de antes; cada título conta do dia da emissão até a
véspera da quitação.

Parecer — critérios 1 a 3:
- 1. Inadimplência. Bloqueio: algum título em aberto vencido há mais de 7 dias (qualquer título do cliente, de
  qualquer emissão). Ressalva: nenhum desses, mas algum título em aberto vencido há 1 a 7 dias. Ok: nenhum título
  vencido em aberto.
- 2. Pontualidade nos últimos 12 meses = dos títulos emitidos nos 365 dias e já quitados, os pagos até 7 dias depois
  do vencimento ÷ os quitados. Menos de 5 quitados (ou nenhum): ressalva, sem olhar o % (é pouco para medir: nem 0%
  reprova). Com 5 ou mais quitados: abaixo de 70% = bloqueio; de 70% até abaixo de 90% = ressalva; 90% ou mais = ok.
- 3. Tempo de cliente = meses completos desde o primeiro título a receber do cliente (não é a data de cadastro nem a
  primeira venda). Nenhum título, ou menos de 6 meses: ressalva. 6 meses ou mais: ok.

Parecer — critérios 4 a 6:
- 4. Limite pedido × o que já usou, nesta ordem: (a) pedido menor ou igual ao limite de hoje no cadastro = ok (não é
  aumento); (b) senão, cliente sem nada em aberto nos 365 dias = bloqueio; (c) senão, pedido até o teto (o teto
  inclusive) = ok; (d) pedido acima do teto e acima de 3 × o maior saldo em aberto = bloqueio; (e) pedido acima do
  teto, até 3 × o maior saldo (3 × exato inclusive) = ressalva.
- 5. Em aberto hoje, pelo saldo (títulos em aberto − parcelas já pagas). Maior que o limite pedido = ressalva (o
  limite novo já começaria estourado). Até o limite pedido (igual inclusive) = ok.
- 6. Compras recentes = dias desde o último título a receber emitido (não olha as vendas). Nenhum título, ou mais de
  90 dias = ressalva. Até 90 dias (o 90º inclusive) = ok.

Parecer — o teto de 2 ×: teto = 2 × o maior saldo em aberto, arredondado para cima para o múltiplo de R$ 500 (o
múltiplo exato fica como está). Maior saldo R$ 1.000: teto R$ 2.000 (não R$ 2.500). Maior saldo R$ 1.100: 2 × dá
R$ 2.200, teto R$ 2.500. Como o teste do teto vem antes do teste de 3 ×, com maior saldo pequeno um pedido acima de
3 × ainda passa: maior saldo R$ 150, teto R$ 500; pedir R$ 500 (3,3 ×) é ok, e pedir R$ 501 já é bloqueio (acima do
teto e acima de 3 ×). Isso acontece com maior saldo abaixo de R$ 166,67 ou entre R$ 250 e R$ 333,33.

Parecer — como sai o veredito: qualquer critério em bloqueio = Não indicado. Sem bloqueio, qualquer ressalva =
Indicado com ressalvas. Os 6 critérios ok = Indicado. O parecer só informa: não grava nem muda nada; a decisão é
registrada à parte, na reanálise (bi/reanalise.py).

Limite sugerido: é o teto do critério 4 (2 × o maior saldo em aberto dos 365 dias, arredondado para cima em R$ 500).
Não depende do limite pedido e pode ser menor que o limite de hoje. Não aparece quando o cliente não teve nada em
aberto nos 365 dias, nem quando há bloqueio por inadimplência ou por pontualidade (o problema é como o cliente paga).
Com bloqueio só no critério 4, ou só com ressalvas, ele aparece.

Outros números do parecer: compras por mês = valor dos títulos emitidos nos 365 dias ÷ 12. Prazo real = mediana dos
dias entre a emissão e o vencimento desses títulos. Atraso médio = média dos dias entre o vencimento e a quitação, só
dos títulos quitados com mais de 7 dias de atraso. Limite pedido ÷ maior saldo em aberto = quantas vezes o pedido é o
maior saldo.

Números fixos e configuráveis: tudo acima é fixo no código (7 dias, 365 dias, 90% e 70%, 5 quitados, 6 meses, 90 dias,
2 × e 3 ×, R$ 500, 500 títulos na tabela, 100 clientes). Configuráveis pelo administrador, em Configurar, só o prazo
mínimo entre reanálises e a validade dos dados do Serasa (bi/reanalise.py).

Retrato: o retrato (retrato) é o que se sabia do cliente na hora de uma reanálise, que bi/reanalise.py grava com o
limite e o prazo liberados: o cadastro, os cartões com todos os títulos do cliente (por título, como o parecer e como
eram antes da conta por parcela: a pontualidade pelos títulos quitados e a inadimplência pelo valor cheio do título,
para as reanálises novas continuarem comparáveis às antigas), o que está em aberto, os 365 dias
do parecer, os últimos 90 dias, o mês a mês (os 12 meses completos antes do mês de hoje), as vendas e devoluções dos
365 dias e o parecer do limite pedido e do liberado (sem o do liberado quando ele é 0).

O que aconteceu depois: não é gravado: sai dos títulos de hoje (depois). São os títulos emitidos depois do dia do
registro (quantos e quanto); dos que venceram há mais de 7 dias, quantos foram pagos até 7 dias depois do vencimento
(quem não pagou continua na conta: pontualidade = pagos em dia ÷ vencidos há mais de 7 dias); a inadimplência de hoje,
de todos os títulos do cliente; o maior saldo em aberto depois do dia do registro (pelo valor cheio, contando o que já
vinha de antes) ÷ o limite liberado; e o limite e o prazo do cadastro de hoje.

Histórico Mais Vida da capa: para a capa de análise de crédito (bi/capa_credito.py, historico_mais_vida), do cliente
inteiro até o dia da extração: a pontualidade dos 365 dias (a mesma conta do critério 2 do parecer, sem o mínimo de 5
quitados), a última compra e os dias com compra nos últimos 90 dias. A última compra e os dias com compra saem das
vendas não canceladas ao cliente (a prazo e à vista), e não dos títulos.
"""
from __future__ import annotations

import datetime as dt
import math
import re

from .cache import Cache

TOLERANCIA = 7  # dias depois do vencimento em que o pagamento ainda é pontual e o atraso ainda não é inadimplência
# A regra do parecer (analisar). Inadimplência hoje sempre bloqueia.
JANELA = 365         # dias de histórico para a pontualidade, o maior saldo em aberto e as compras
PONTUAL_OK = 0.9     # pontualidade a partir da qual o critério passa (as mesmas faixas de cor do cartão)
PONTUAL_MIN = 0.7    # abaixo disso, não indicado (só com MIN_QUITADOS ou mais títulos quitados na janela)
MIN_QUITADOS = 5     # menos títulos quitados na janela que isso: pouco para medir (ressalva, sem olhar o %)
MESES_CLIENTE = 6    # tempo de cliente (pelo primeiro título) abaixo do qual fica a ressalva
DIAS_SEM_COMPRA = 90
FOLGA_OK = 2         # limite pedido até 2x o maior saldo em aberto da janela (arredondado): passa; é o sugerido
FOLGA_MAX = 3        # acima de 3x e do teto de 2x arredondado (o teto é testado antes): não indicado
ARREDONDAR = 500     # o teto de 2x (e o limite sugerido) é arredondado para cima em R$ 500; o múltiplo exato fica
# Os mesmos limites para a página (o "como calcula" e o texto do limite sugerido).
REGRA = {"janela_dias": JANELA, "pontual_ok": PONTUAL_OK, "pontual_min": PONTUAL_MIN, "min_quitados": MIN_QUITADOS,
         "meses_cliente": MESES_CLIENTE, "dias_sem_compra": DIAS_SEM_COMPRA, "folga_ok": FOLGA_OK,
         "folga_max": FOLGA_MAX, "arredondar": ARREDONDAR, "tolerancia": TOLERANCIA}
CRITERIOS = {  # chave -> nome na página, na ordem em que aparecem
    "inadimplencia": "Inadimplência", "pontualidade": "Pontualidade nos últimos 12 meses",
    "tempo": "Tempo de cliente", "folga": "Limite pedido × o que já usou", "em_aberto": "Em aberto hoje",
    "recente": "Compras recentes",
}
# O retrato de uma reanálise. A versão sobe quando uma chave muda de sentido ou sai (chave nova não muda a versão).
RETRATO_VERSAO = 1
JANELA_CURTA = 90  # dias dos "últimos 3 meses" do retrato
ATRASO_GRAVE = 30  # dias depois do vencimento: o retrato conta os títulos pagos com mais atraso que isso
MAX_TITULOS = 500  # boletos na tabela (com todas as parcelas de cada um)
PARCELAS_POR_TITULO = 12  # para achar os boletos da tabela: lê de início até 500 × 12 parcelas (no ERP, no máximo 9)
MAX_BUSCA = 30
MIN_CNPJ = 3  # dígitos para a busca procurar pelo CNPJ (menos que isso acharia CNPJs ao acaso)
MAX_CLIENTES = 100
# A situação ordenada da melhor para a pior (a mesma conta de situacao() abaixo, em SQL), sobre a parcela x.
GRAVIDADE = (f"CASE WHEN x.quitado = 1 THEN CASE WHEN x.dias > {TOLERANCIA} THEN 2 ELSE 0 END "
             f"WHEN x.dias > {TOLERANCIA} THEN 4 WHEN x.dias > 0 THEN 3 ELSE 1 END")
# Colunas da tabela que dá para ordenar: chave da página -> expressão sobre a parcela x (Credito._linhas). As do
# boleto (emissão, nota, cliente, vendedor, valor total e já pago) são iguais em todas as parcelas dele; as da parcela
# (vencimento, quitação, atraso e situação) põem o boleto onde cai a primeira parcela dele (Credito._tabela).
ORDENS = {
    "emissao": "x.emissao",
    "titulo": "COALESCE(TRY_CAST(x.nota AS BIGINT), x.id_titulo)",  # a nota (no modo por título, o código do título)
    "cliente": "x.cliente",
    "vendedor": "list_position(CAST(? AS INTEGER[]), x.id_vendedor)",  # pelo nome que a página mostra
    "vencimento": "x.vencimento", "quitacao": "x.quitacao", "valor": "x.total", "pago": "x.pago_titulo",
    "dias": "x.dias", "situacao": GRAVIDADE,
}
# O que cada coluna de ordenar precisa juntar à parcela (Credito._base) e as que são da parcela, não do boleto.
JUNTAR = {"cliente": "cliente", "titulo": "nota", "pago": "pago_titulo"}
DA_PARCELA = {"vencimento", "quitacao", "dias", "situacao"}
MAX_NIVEIS = 3  # colunas da ordem da tabela: a primeira manda e as outras desempatam (o mesmo de web/js/util.js)


def _marcas(ids) -> str:
    return ",".join("?" * len(ids))


def _cnpj_formatado(digitos: str | None) -> str | None:
    """"11222333000181" -> "11.222.333/0001-81" (o mesmo de bi/capa_credito.py, que importa este módulo)."""
    d = digitos or ""
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else (d or None)


def niveis_da_ordem(ordem: str | None, sentido: str | None) -> list[tuple[str, str]]:
    """A ordem da tabela de títulos em níveis: ordem "valor,cliente" e sentido "desc,asc" -> [("valor", "desc"),
    ("cliente", "asc")]; a primeira coluna manda e as outras desempatam. Sem ordem: pela emissão (mais recente primeiro,
    se o sentido não vier); ordem sem sentido: crescente em todas. Coluna fora de ORDENS ou repetida, sentido
    inválido, quantidades diferentes ou mais de MAX_NIVEIS colunas -> ValueError."""
    if ordem is None:
        if sentido not in (None, "asc", "desc"):
            raise ValueError(f"sentido inválido: {sentido}")
        return [("emissao", sentido or "desc")]
    colunas = ordem.split(",")
    sentidos = sentido.split(",") if sentido is not None else ["asc"] * len(colunas)
    for c in colunas:
        if c not in ORDENS:
            raise ValueError(f"coluna inválida para ordenar: {c}")
    for x in sentidos:
        if x not in ("asc", "desc"):
            raise ValueError(f"sentido inválido: {x}")
    if len(sentidos) != len(colunas):
        raise ValueError("a ordem precisa de um sentido para cada coluna")
    if len(set(colunas)) != len(colunas):
        raise ValueError("coluna repetida na ordem")
    if len(colunas) > MAX_NIVEIS:
        raise ValueError(f"ordene por no máximo {MAX_NIVEIS} colunas")
    return list(zip(colunas, sentidos))


def _reais(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _pct(v: float) -> str:
    return f"{v * 100:.1f}".replace(".", ",") + "%"


def _plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def _meses(de: dt.date, ate: dt.date) -> int:
    """Meses completos de `de` até `ate`."""
    return (ate.year - de.year) * 12 + ate.month - de.month - (ate.day < de.day)


def _ha(meses: int) -> str:
    if meses < 1:
        return "há menos de um mês"
    anos, resto = divmod(meses, 12)
    if not anos:
        return f"há {_plural(meses, 'mês', 'meses')}"
    return f"há {_plural(anos, 'ano', 'anos')}" + (f" e {_plural(resto, 'mês', 'meses')}" if resto else "")


def _arred(v, casas: int = 2) -> float | None:
    """Número para o retrato (JSON): arredondado; None, NaN e infinito viram None."""
    if v is None:
        return None
    v = float(v)
    return round(v, casas) if math.isfinite(v) else None


def _iso(d: dt.date | None) -> str | None:
    return d.isoformat() if d else None


def _ultimos_meses(hoje: dt.date, n: int = 12) -> list[dt.date]:
    """Os n meses completos antes do mês de hoje (dia 1º), do mais antigo para o mais recente."""
    atual = hoje.year * 12 + hoje.month - 1
    return [dt.date(m // 12, m % 12 + 1, 1) for m in range(atual - n, atual)]


def dias_prazo(nome: str | None) -> list[int] | None:
    """Os dias de um prazo do ERP (o nome da opção de pagamento): "14, 21 E 28 DIAS" -> [14, 21, 28], "01 DIA" -> [1],
    "A VISTA" -> [0]. Sem prazo ou sem número -> None."""
    if not nome:
        return None
    dias = [int(n) for n in re.findall(r"\d+", nome)]
    if dias:
        return dias
    return [0] if "VISTA" in nome.upper() else None


def perfil_do_retrato(r: dict) -> dict:
    """Os números com que as reanálises parecidas são comparadas (bi/reanalise.py), tirados de um retrato gravado; os
    de hoje saem de Credito.perfil, com as mesmas chaves."""
    doze, parecer = r.get("ultimos_12_meses") or {}, (r.get("parecer") or {}).get("pedido") or {}
    return {"pontualidade_12m": doze.get("pontualidade"), "compras_mes_12m": doze.get("compras_mes"),
            "maior_saldo_12m": doze.get("maior_saldo"), "meses_cliente": (r.get("historico") or {}).get("meses_cliente"),
            "inadimplencia": (r.get("aberto_hoje") or {}).get("inadimplencia"),
            "pedido_vezes_maior_saldo": parecer.get("vezes_maior_saldo")}


def situacao(quitado: bool, dias: int) -> str:
    if quitado:
        return "quitado_atraso" if dias > TOLERANCIA else "quitado"
    if dias > TOLERANCIA:
        return "inadimplente"
    return "vencido" if dias > 0 else "a_vencer"


SEM_NUMERO_DOS_PRAZOS = ("os dados do ERP ainda não trazem o número dos prazos (chegam com a próxima leitura do coletor "
                         "atualizado)")


class Credito:
    def __init__(self, cache: Cache, nomes_vendedores):
        """nomes_vendedores: função que devolve {id: nome} (a mesma das Projeções e do Assistente)."""
        self.cache = cache
        self.nomes_vendedores = nomes_vendedores

    def hoje(self) -> dt.date:
        v = self.cache.info.get("extraido_em")
        return dt.datetime.fromisoformat(v).date() if v else dt.date.today()

    def _conferir(self) -> None:
        if not self.cache.pronto():
            raise RuntimeError("os dados ainda estão sendo preparados")
        if self.cache.sem_credito:
            if self.cache.info.get("credito_erro"):
                raise RuntimeError("não deu para ler os títulos a receber no banco do ERP; o computador da empresa "
                                   "tenta de novo na próxima cópia do banco")
            raise RuntimeError("os dados de crédito ainda não chegaram do computador da empresa; aparecem depois da "
                               "próxima atualização")

    def _parcelas(self) -> tuple[str, str, str, str]:
        """(junção, pago, parcelas, pagas) sobre o título t: sem a tabela das parcelas no cache, conta só o título
        quitado como pago."""
        if self.cache.sem_parcelas:
            return "", "CASE WHEN t.quitado = 1 THEN t.total ELSE 0 END", "1", "t.quitado"
        return (" LEFT JOIN titulos_parcelas p ON p.id = t.id",
                "COALESCE(p.pago, CASE WHEN t.quitado = 1 THEN t.total ELSE 0 END)", "COALESCE(p.parcelas, 1)",
                "COALESCE(p.pagas, t.quitado)")

    def por_parcela(self) -> bool:
        """A tabela e os cartões de pontualidade e inadimplência contam parcela a parcela? Sem as parcelas uma a uma no
        cache (o computador da empresa com o código anterior), contam por título."""
        return not self.cache.sem_parcelas_detalhe

    def _base(self, juntar: set[str] | frozenset[str] = frozenset()) -> str:
        """Uma parcela por linha (no modo por título, um título por linha), sobre o título t, para pôr WHERE de t no fim:
        id_titulo, numero, id_cliente, id_vendedor, emissao (do título); vencimento, quitacao (só na quitada), quitado,
        valor e pago (da parcela); total e titulo_quitado (do título); n_parcelas e n_pagas (só no modo por título: no
        outro, saem das parcelas). juntar: "cliente" (o nome), "nota" (nota e prazo do título) e "pago_titulo" (o já
        pago do título); o que não for pedido vem vazio, para a busca da ordem não juntar tabelas à toa."""
        junta_tp, pago_t, parcelas_t, pagas_t = self._parcelas()
        juntas = " LEFT JOIN clientes c ON c.id = t.id_cliente" if "cliente" in juntar else ""
        cliente = "c.nome" if "cliente" in juntar else "CAST(NULL AS VARCHAR)"
        if not self.por_parcela():
            return ("SELECT t.id AS id_titulo, CAST(NULL AS INTEGER) AS numero, t.id_cliente, "
                    f"{cliente} AS cliente, t.id_vendedor, t.emissao, t.vencimento, "
                    "CASE WHEN t.quitado = 1 THEN t.quitacao END AS quitacao, t.quitado, t.total AS valor, "
                    f"{pago_t} AS pago, t.total, t.quitado AS titulo_quitado, {pago_t} AS pago_titulo, "
                    "CAST(NULL AS VARCHAR) AS nota, CAST(NULL AS VARCHAR) AS prazo, "
                    f"{parcelas_t} AS n_parcelas, {pagas_t} AS n_pagas "
                    f"FROM titulos_receber t{junta_tp}{juntas}")
        if "nota" in juntar:
            juntas += " LEFT JOIN titulos_detalhes d ON d.id = t.id"
        if "pago_titulo" in juntar:
            juntas += junta_tp
        nada = "CAST(NULL AS VARCHAR)"
        # O já pago da parcela é a mesma conta de titulos_parcelas (bi/cache.py), para somar igual ao do título.
        return ("SELECT q.id_titulo, q.numero, t.id_cliente, "
                f"{cliente} AS cliente, t.id_vendedor, t.emissao, q.vencimento, "
                "CASE WHEN q.quitado = 1 THEN COALESCE(q.quitacao, t.quitacao) END AS quitacao, q.quitado, q.valor, "
                "CASE WHEN q.quitado = 1 THEN q.valor ELSE LEAST(COALESCE(q.recebido, 0), q.valor) END AS pago, "
                "t.total, t.quitado AS titulo_quitado, "
                f"{pago_t if 'pago_titulo' in juntar else 'CAST(NULL AS DOUBLE)'} AS pago_titulo, "
                f"{'d.nota' if 'nota' in juntar else nada} AS nota, {'d.prazo' if 'nota' in juntar else nada} AS prazo, "
                "CAST(NULL AS INTEGER) AS n_parcelas, CAST(NULL AS INTEGER) AS n_pagas "
                f"FROM parcelas_receber q JOIN titulos_receber t ON t.id = q.id_titulo{juntas}")

    def _do_boleto(self, juntar: set[str] | frozenset[str] = frozenset()) -> str:
        """Um título por linha, com as colunas do boleto que ORDENS usa (id_titulo, emissao, id_vendedor, total, cliente,
        nota, pago_titulo), para pôr WHERE de t no fim: a ordem só por elas não precisa ler as parcelas."""
        if not self.por_parcela():
            return self._base(juntar)
        junta_tp, pago_t, _, _ = self._parcelas()
        juntas = ((" LEFT JOIN clientes c ON c.id = t.id_cliente" if "cliente" in juntar else "")
                  + (" LEFT JOIN titulos_detalhes d ON d.id = t.id" if "nota" in juntar else "")
                  + (junta_tp if "pago_titulo" in juntar else ""))
        return ("SELECT t.id AS id_titulo, t.emissao, t.id_vendedor, t.total, "
                f"{'c.nome' if 'cliente' in juntar else 'CAST(NULL AS VARCHAR)'} AS cliente, "
                f"{'d.nota' if 'nota' in juntar else 'CAST(NULL AS VARCHAR)'} AS nota, "
                f"{pago_t if 'pago_titulo' in juntar else 'CAST(NULL AS DOUBLE)'} AS pago_titulo "
                f"FROM titulos_receber t{juntas}")

    def _linhas(self, where: str, juntar: set[str] | frozenset[str] = frozenset()) -> str:
        """As parcelas do filtro com os dias de atraso (o 1º ? é hoje; depois vêm os do WHERE)."""
        return ("SELECT b.*, datediff('day', b.vencimento, CASE WHEN b.quitado = 1 THEN b.quitacao ELSE ? END) AS dias "
                f"FROM ({self._base(juntar)}{where}) b")

    # --- o acesso -------------------------------------------------------------------------
    @staticmethod
    def _do_acesso(permitidos) -> tuple[str, list]:
        """(condição SQL sobre o cliente c, parâmetros): o cliente é da carteira de um dos vendedores do acesso ou tem
        algum título de um deles. Sem vendedores: nenhum cliente."""
        if not permitidos:
            return "FALSE", []
        ids = sorted(permitidos)
        return (f"(c.id_vendedor IN ({_marcas(ids)}) OR EXISTS (SELECT 1 FROM titulos_receber ta "
                f"WHERE ta.id_cliente = c.id AND ta.id_vendedor IN ({_marcas(ids)})))", ids + ids)

    def no_acesso(self, cliente: int, permitidos: set[int] | frozenset[int] | None) -> bool:
        """O cliente é dos vendedores do acesso (da carteira de um deles ou com algum título de um deles)? None =
        acesso a todos os vendedores."""
        if permitidos is None:
            return True
        condicao, params = self._do_acesso(permitidos)
        return bool(self.cache.consulta(f"SELECT EXISTS (SELECT 1 FROM clientes c WHERE c.id = ? AND {condicao})",
                                        [cliente, *params])[0][0])

    def conferir_cliente(self, cliente, permitidos: set[int] | frozenset[int] | None) -> None:
        """Para as rotas de um cliente (reanálises, Serasa): cliente fora do acesso -> PermissionError. Código que não é
        número fica para quem trata o pedido (ValueError lá)."""
        if permitidos is None:
            return
        try:
            cliente = int(cliente)
        except (TypeError, ValueError):
            return
        self._conferir()
        if not self.no_acesso(cliente, permitidos):
            raise PermissionError(f"o cliente {cliente} não é dos vendedores do seu acesso")

    # --- busca de cliente ---------------------------------------------------------------
    def buscar(self, texto: str, limite: int = MAX_BUSCA, permitidos: set[int] | frozenset[int] | None = None
               ) -> list[dict]:
        """Clientes pelo nome ou pela razão social (sem acento nem caixa, em qualquer parte) ou pelo CNPJ (o começo
        dele, com ou sem os pontos, a partir de MIN_CNPJ dígitos: a raiz de 8 acha as filiais). O código do cliente não
        busca (só cliente_da_busca, para quem já tem o código). Primeiro quem bate pelo CNPJ, depois quem começa com o
        texto e, entre esses, quem tem títulos. Sem o detalhe ou o CNPJ no cache, busca sem eles. permitidos: os
        vendedores do acesso (só os clientes deles; None = todos)."""
        self._conferir()
        texto = (texto or "").strip()
        if not texto:
            return []
        digitos = re.sub(r"\D", "", texto) if re.fullmatch(r"[\d.\-/\s]+", texto) else ""
        if len(digitos) < MIN_CNPJ:
            digitos = ""
        razao, _ = self._colunas_busca()
        condicao = ("(strip_accents(lower(c.nome)) LIKE '%' || b.q || '%' "
                    f"OR strip_accents(lower({razao})) LIKE '%' || b.q || '%' "
                    "OR (b.d <> '' AND starts_with(COALESCE(k.cnpj, ''), b.d)))")
        ordem = ("NOT (b.d <> '' AND starts_with(COALESCE(k.cnpj, ''), b.d)), "
                 f"NOT (starts_with(strip_accents(lower(c.nome)), b.q) "
                 f"OR starts_with(strip_accents(lower(COALESCE({razao}, ''))), b.q))")
        return self._achar(condicao, [texto, digitos], ordem, limite, permitidos)

    def cliente_da_busca(self, cliente, permitidos: set[int] | frozenset[int] | None = None) -> list[dict]:
        """O cliente desse código como a busca o mostra (nome, razão social, CNPJ, carteira), para a página que já tem o
        código (o link da capa de análise); [] se não existe ou não é do acesso. Código que não é número -> ValueError."""
        self._conferir()
        try:
            cliente = int(cliente)
        except (TypeError, ValueError):
            raise ValueError(f"código de cliente inválido: {cliente!r}") from None
        return self._achar("c.id = b.id", [cliente], "TRUE", 1, permitidos, por_codigo=True)

    def _colunas_busca(self) -> tuple[str, str]:
        """(a razão social, as junções) da busca: o detalhe e o CNPJ podem faltar num cache de versão anterior."""
        razao = "CAST(NULL AS VARCHAR)" if self.cache.sem_detalhe else "x.razao_social"
        junta = ("" if self.cache.sem_detalhe else " LEFT JOIN clientes_detalhes x ON x.id = c.id") + (
            " LEFT JOIN (SELECT CAST(NULL AS INTEGER) AS id, CAST(NULL AS VARCHAR) AS cnpj WHERE FALSE) k ON k.id = c.id"
            if self.cache.sem_cnpj else
            " LEFT JOIN (SELECT id, MIN(cnpj) AS cnpj FROM clientes_cnpj GROUP BY id) k ON k.id = c.id")
        return razao, junta

    def _achar(self, condicao: str, params: list, ordem: str, limite: int,
               permitidos: set[int] | frozenset[int] | None, por_codigo: bool = False) -> list[dict]:
        """Os clientes da condição (sobre c, x, k e b: o texto em b.q e os dígitos em b.d, ou o código em b.id), na ordem
        dada e, depois dela, quem tem títulos primeiro e pelo nome."""
        razao, junta = self._colunas_busca()
        nomes = self.nomes_vendedores()
        acesso, params_acesso = ("TRUE", []) if permitidos is None else self._do_acesso(permitidos)
        base = "SELECT CAST(? AS INTEGER) AS id" if por_codigo else "SELECT strip_accents(lower(?)) AS q, ? AS d"
        linhas = self.cache.consulta(
            f"WITH b AS ({base}), "
            f"achados AS (SELECT c.id, c.nome, c.id_vendedor, {razao} AS razao_social, k.cnpj, "
            f"  dense_rank() OVER (ORDER BY {ordem}) AS o "
            f"  FROM clientes c CROSS JOIN b{junta} WHERE {condicao} AND {acesso}) "
            "SELECT a.id, a.nome, a.id_vendedor, a.razao_social, a.cnpj, COUNT(t.id) AS n FROM achados a "
            "LEFT JOIN titulos_receber t ON t.id_cliente = a.id "
            "GROUP BY a.id, a.nome, a.id_vendedor, a.razao_social, a.cnpj, a.o "
            "ORDER BY a.o, n = 0, a.nome LIMIT ?",
            [*params, *params_acesso, max(1, min(limite, MAX_BUSCA))])
        bloqueios = self._bloqueios([i for i, *_ in linhas]) or {}
        return [{"id": i, "nome": n, "razao_social": (r or "").strip() or None, "cnpj": _cnpj_formatado(k),
                 "carteira": nomes.get(v) if v else None, "titulos": t,
                 "bloqueado": bool(bloqueios.get(i, {}).get("bloqueado"))} for i, n, v, r, k, t in linhas]

    def _bloqueios(self, clientes: list[int]) -> dict[int, dict] | None:
        """O bloqueio de hoje no cadastro do ERP de cada cliente: {cliente: {bloqueado, data, observacao}}; quem não está
        na tabela não está bloqueado nem tem observação. data é a do campo do bloqueio no ERP (de quando o cliente foi
        bloqueado; desbloqueado, ela e a observação costumam ficar). None: o cache ainda não tem a tabela (o computador
        da empresa com o código anterior)."""
        if self.cache.sem_bloqueio:
            return None
        if not clientes:
            return {}
        achados = {i: {"bloqueado": bool(b), "data": d, "observacao": o} for i, b, d, o in self.cache.consulta(
            f"SELECT id, bloqueado, data, observacao FROM clientes_bloqueio WHERE id IN ({_marcas(clientes)})", clientes)}
        return {c: achados.get(c, {"bloqueado": False, "data": None, "observacao": None}) for c in clientes}

    # --- a página -----------------------------------------------------------------------
    def calcular(self, clientes: list[int] | None = None, mes: int | None = None, ano: int | None = None,
                 vendedor: int | None = None, permitidos: set[int] | None = None, ordem: str | None = None,
                 sentido: str | None = None) -> dict:
        """Cartões e títulos do filtro. clientes: um ou mais códigos (os limites somam); None ou vazio = todos.
        permitidos: os vendedores do acesso, cujos títulos contam (o limite e o em aberto do cliente continuam do
        cliente inteiro); None = todos. Cliente escolhido que não é deles -> PermissionError. ordem e sentido: as
        colunas da tabela de títulos (ORDENS) e "asc" ou "desc", separados por vírgula, até MAX_NIVEIS (a primeira
        manda, as outras desempatam: niveis_da_ordem); sem ordem, da emissão mais recente para a mais antiga.
        Parâmetro inválido -> ValueError."""
        self._conferir()
        hoje = self.hoje()
        clientes = list(dict.fromkeys(clientes or []))  # sem repetir, na ordem em que foram escolhidos
        if len(clientes) > MAX_CLIENTES:
            raise ValueError(f"escolha no máximo {MAX_CLIENTES} clientes")
        for c in clientes if permitidos is not None else ():
            if not self.no_acesso(c, permitidos):
                raise PermissionError(f"o cliente {c} não é dos vendedores do seu acesso")
        if mes is not None and not 1 <= mes <= 12:
            raise ValueError(f"mês inválido: {mes}")
        if ano is not None and not 1900 <= ano <= hoje.year + 1:
            raise ValueError(f"ano inválido: {ano}")
        niveis = niveis_da_ordem(ordem, sentido)
        nomes = self.nomes_vendedores()
        junta, pago, _, _ = self._parcelas()
        dados_clientes = self._clientes(clientes, nomes, junta, pago) if clientes else []

        onde, params = [], []
        if clientes:
            onde.append(f"t.id_cliente IN ({_marcas(clientes)})")
            params += clientes
        if vendedor is not None:
            onde.append("t.id_vendedor = ?")
            params.append(vendedor)
        if permitidos is not None:
            onde.append(f"t.id_vendedor IN ({_marcas(permitidos)})" if permitidos else "FALSE")
            params += sorted(permitidos)
        if mes is not None:
            onde.append("month(t.emissao) = ?")
            params.append(mes)
        if ano is not None:
            onde.append("year(t.emissao) = ?")
            params.append(ano)
        where = f" WHERE {' AND '.join(onde)}" if onde else ""

        # Compras por título; pontualidade e inadimplência por parcela (no modo por título, pelo título).
        k = self._cartoes_titulos(where, params, hoje)
        linhas, quitadas, atrasadas, inadimplencia = self.cache.consulta(
            "SELECT COUNT(*), COUNT(*) FILTER (WHERE quitado = 1), "
            f"COUNT(*) FILTER (WHERE quitado = 1 AND quitacao > vencimento + {TOLERANCIA}), "
            "COALESCE(SUM(valor - pago) FILTER (WHERE quitado = 0 AND vencimento < ? AND valor - pago > 0.005), 0) "
            f"FROM ({self._base()}{where}) b", [hoje - dt.timedelta(days=TOLERANCIA), *params])[0]
        por_parcela = self.por_parcela()
        k.update(pontualidade=(quitadas - atrasadas) / quitadas if quitadas else None, quitados=quitadas,
                 quitados_atrasados=atrasadas, inadimplencia=inadimplencia,
                 unidade="parcelas" if por_parcela else "titulos")
        titulos = self._tabela(where, params, hoje, niveis, nomes)

        avisos = []
        if self.cache.sem_parcelas:  # o resumo por título (titulos_parcelas), que o limite usa
            avisos.append("As parcelas dos títulos ainda não chegaram do computador da empresa: "
                          + ("o limite já utilizado e o restante ainda não descontam" if por_parcela else
                             "o valor já pago e o limite restante ainda não descontam") + " as parcelas pagas.")
        if not por_parcela:
            avisos.append(("Não deu para ler as parcelas uma a uma no banco do ERP" if self.cache.info.get(
                "parcelas_detalhe_erro") else "As parcelas uma a uma ainda não chegaram do computador da empresa")
                + ": a tabela, a pontualidade e a inadimplência contam por título, pelo vencimento da última parcela, "
                  "até a próxima atualização.")
        if clientes and self.cache.sem_bloqueio:
            avisos.append(self.aviso_bloqueio())
        return {
            "data_ref": self.cache.data_ref(),
            "extraido_em": self.cache.info.get("extraido_em"),
            "hoje": hoje,
            "por_parcela": por_parcela,
            "filtros": {"clientes": clientes, "mes": mes, "ano": ano, "vendedor": vendedor},
            "ordem": {"coluna": niveis[0][0], "sentido": niveis[0][1]},  # a que manda
            "ordens": [{"coluna": c, "sentido": x} for c, x in niveis],
            "opcoes": self._opcoes(hoje, nomes, permitidos),
            "clientes": dados_clientes,
            "credito": self._soma(dados_clientes) if dados_clientes else None,
            "cartoes": k,
            # total: títulos (boletos) do filtro; parcelas: as linhas deles; mostrando: os boletos da tabela
            "titulos": {"linhas": titulos, "total": k["quantidade"], "parcelas": linhas, "mostrando": len(titulos)},
            "regra_parecer": REGRA,
            "avisos": avisos,
        }

    def _cartoes_titulos(self, where: str, params: list, hoje: dt.date) -> dict:
        """Os cartões por título (WHERE sobre o título t): as compras (valor, quantidade, ticket) e, como eram antes da
        conta por parcela, a pontualidade pelos títulos quitados e a inadimplência pelo valor cheio dos títulos em aberto
        vencidos há mais de TOLERANCIA dias. A página troca as duas últimas pelas das parcelas; o retrato da reanálise
        guarda estas, como o parecer."""
        valor, quantidade, quitados, atrasados, inadimplencia = self.cache.consulta(
            "SELECT COALESCE(SUM(total), 0), COUNT(*), COUNT(*) FILTER (WHERE quitado = 1), "
            f"COUNT(*) FILTER (WHERE quitado = 1 AND quitacao > vencimento + {TOLERANCIA}), "
            "COALESCE(SUM(total) FILTER (WHERE quitado = 0 AND vencimento < ?), 0) "
            f"FROM titulos_receber t{where}", [hoje - dt.timedelta(days=TOLERANCIA), *params])[0]
        return {"valor": valor, "quantidade": quantidade, "ticket": valor / quantidade if quantidade else None,
                "pontualidade": (quitados - atrasados) / quitados if quitados else None,
                "quitados": quitados, "quitados_atrasados": atrasados, "inadimplencia": inadimplencia}

    def _tabela(self, where: str, params: list, hoje: dt.date, niveis: list[tuple[str, str]],
                nomes: dict[int, str]) -> list[dict]:
        """Os boletos da tabela, cada um com as parcelas dele (itens, na ordem do número), até MAX_TITULOS boletos.
        Ordenada aqui (e não na página), para valer para o filtro inteiro. Primeiro acha os boletos: as parcelas na
        ordem pedida (cada nível com os vazios no fim; o desempate final é a emissão mais recente, o título maior e o
        número da parcela), e cada boleto fica onde aparece a primeira parcela dele. Depois lê as parcelas desses
        boletos. Só junta à busca o que a ordem precisa (o nome do cliente, a nota, o já pago do título)."""
        colunas = {c for c, _ in niveis}
        juntar = {JUNTAR[c] for c in colunas if c in JUNTAR}
        por_nome = [sorted(nomes, key=lambda v: nomes[v].lower())] if "vendedor" in colunas else []
        ordem_sql = ", ".join(f"{ORDENS[c]} {x.upper()} NULLS LAST" for c, x in niveis)
        if not colunas & DA_PARCELA:
            # Só colunas do boleto (a ordem padrão também): a ordem é a dos títulos, sem ler as parcelas.
            ids = [i for (i,) in self.cache.consulta(
                f"SELECT x.id_titulo FROM ({self._do_boleto(juntar)}{where}) x "
                f"ORDER BY {ordem_sql}, x.emissao DESC, x.id_titulo DESC LIMIT ?", [*params, *por_nome, MAX_TITULOS])]
        else:
            corte = MAX_TITULOS * PARCELAS_POR_TITULO
            while True:
                achadas = [i for (i,) in self.cache.consulta(
                    f"SELECT x.id_titulo FROM ({self._linhas(where, juntar)}) x "
                    f"ORDER BY {ordem_sql}, x.emissao DESC, x.id_titulo DESC, x.numero LIMIT ?",
                    [hoje, *params, *por_nome, corte])]
                ids = list(dict.fromkeys(achadas))[:MAX_TITULOS]  # cada boleto na posição da primeira parcela dele
                if len(ids) == MAX_TITULOS or len(achadas) < corte:
                    break
                corte *= 4  # boletos com parcelas demais: lê mais (no ERP não acontece)
        if not ids:
            return []
        boletos: dict[int, dict] = {}
        # A lista de códigos escrita na consulta (e não um parâmetro de lista): o DuckDB filtra já na leitura.
        for (i, numero, idc, nomec, v, emissao, venc, quit, quitado, valor, pg, total, titulo_quitado, nota, prazo,
             n, npg, dias) in self.cache.consulta(
                "SELECT x.id_titulo, x.numero, x.id_cliente, x.cliente, x.id_vendedor, x.emissao, x.vencimento, "
                "x.quitacao, x.quitado, x.valor, x.pago, x.total, x.titulo_quitado, x.nota, x.prazo, x.n_parcelas, "
                "x.n_pagas, x.dias "
                f"FROM ({self._linhas(f' WHERE t.id IN ({_marcas(ids)})', {'cliente', 'nota'})}) x "
                "ORDER BY x.id_titulo, x.numero", [hoje, *ids]):
            b = boletos.get(i)
            if b is None:
                b = boletos[i] = {
                    "id": i, "id_cliente": idc, "cliente": nomec, "vendedor": nomes.get(v) or f"Vendedor {v}",
                    "emissao": emissao, "nota": nota, "prazo": prazo, "valor": total, "quitado": bool(titulo_quitado),
                    "parcelas": n, "pagas": npg, "itens": []}
            b["itens"].append({
                "numero": numero, "vencimento": venc, "quitacao": quit, "quitado": bool(quitado), "valor": valor,
                "pago": pg, "saldo": 0.0 if quitado else valor - pg, "dias_atraso": dias,
                "situacao": situacao(bool(quitado), dias or 0)})
        saida = []
        for i in ids:
            b = boletos[i]
            itens = b["itens"]
            b["pago"] = sum(p["pago"] for p in itens)
            b["saldo"] = 0.0 if b["quitado"] else b["valor"] - b["pago"]
            if b["parcelas"] is None:  # parcela a parcela: as contagens saem das parcelas
                b["parcelas"], b["pagas"] = len(itens), sum(p["quitado"] for p in itens)
            saida.append(b)
        return saida

    def _clientes(self, clientes: list[int], nomes: dict[int, str], junta: str, pago: str) -> list[dict]:
        """Limite, prazo e o que cada cliente tem em aberto. O limite é do cliente: todos os títulos em aberto dele o
        consomem, de qualquer vendedor e emissão, menos as parcelas já pagas."""
        cadastro = {i: r for i, *r in self.cache.consulta(
            "SELECT c.id, c.nome, c.id_vendedor, k.limite, k.prazo FROM clientes c "
            f"LEFT JOIN clientes_credito k ON k.id = c.id WHERE c.id IN ({_marcas(clientes)})", clientes)}
        faltam = [c for c in clientes if c not in cadastro]
        if faltam:
            raise ValueError(f"cliente não encontrado: {', '.join(map(str, faltam))}")
        abertos = {i: (qtd, total, pg) for i, qtd, total, pg in self.cache.consulta(
            f"SELECT t.id_cliente, COUNT(*), SUM(t.total), SUM({pago}) FROM titulos_receber t{junta} "
            f"WHERE t.id_cliente IN ({_marcas(clientes)}) AND t.quitacao IS NULL GROUP BY 1", clientes)}
        bloqueios = self._bloqueios(clientes)
        saida = []
        for c in clientes:
            nome, carteira, limite, prazo = cadastro[c]
            qtd, total, pg = abertos.get(c, (0, 0.0, 0.0))
            limite = float(limite or 0)
            saida.append({
                "id": c, "nome": nome, "carteira": nomes.get(carteira) if carteira else None, "prazo": prazo,
                "limite": limite, "qtd_abertos": qtd, "titulos_abertos": total, "pago_parcelas": pg,
                "em_aberto": total - pg, "restante": limite - (total - pg),
                "usado": (total - pg) / limite if limite > 0 else None,
                "bloqueio": None if bloqueios is None else bloqueios[c],  # None: ainda não chegou do computador
            })
        return saida

    @staticmethod
    def _soma(clientes: list[dict]) -> dict:
        soma = {k: sum(c[k] for c in clientes) for k in ("limite", "qtd_abertos", "titulos_abertos", "pago_parcelas",
                                                          "em_aberto", "restante")}
        prazos = sorted({c["prazo"] or "não informado" for c in clientes})
        carteiras = sorted({c["carteira"] or "sem vendedor" for c in clientes})
        sem_bloqueio = any(c["bloqueio"] is None for c in clientes)
        return {**soma, "usado": soma["em_aberto"] / soma["limite"] if soma["limite"] > 0 else None,
                "prazos": prazos, "carteiras": carteiras,
                "bloqueados": None if sem_bloqueio else sum(1 for c in clientes if c["bloqueio"]["bloqueado"])}

    def aviso_bloqueio(self) -> str:
        """Por que o bloqueio dos clientes no ERP não aparece (o cache não tem a tabela)."""
        if self.cache.info.get("bloqueio_erro"):
            return ("Não deu para ler o bloqueio dos clientes no banco do ERP: o computador da empresa tenta de novo na "
                    "próxima cópia do banco.")
        return ("O bloqueio dos clientes no ERP ainda não chegou do computador da empresa: aparece depois da próxima "
                "atualização.")

    def _opcoes(self, hoje: dt.date, nomes: dict[int, str], permitidos: set[int] | None) -> dict:
        filtro, params = ("", []) if permitidos is None else (
            f" WHERE id_vendedor IN ({_marcas(permitidos)})" if permitidos else " WHERE FALSE", sorted(permitidos))
        ids = [r[0] for r in self.cache.consulta(f"SELECT DISTINCT id_vendedor FROM titulos_receber{filtro}", params)]
        vendedores = sorted(({"id": v, "nome": nomes.get(v) or ("Sem vendedor" if v == 0 else f"Vendedor {v}")}
                             for v in ids), key=lambda x: x["nome"].lower())
        # Datas de emissão digitadas erradas (ano 7190) não viram opção.
        anos = [r[0] for r in self.cache.consulta(
            "SELECT DISTINCT year(emissao) AS a FROM titulos_receber WHERE year(emissao) <= ? ORDER BY a DESC",
            [hoje.year])]
        return {"vendedores": vendedores, "anos": anos}

    # --- prazos do ERP ----------------------------------------------------------------------
    def prazos(self) -> list[str]:
        """Os prazos (nomes das opções de pagamento do ERP) que algum cliente tem no cadastro, na ordem dos dias: A VISTA,
        01 DIA, 02 DIAS…; os parcelados pelo primeiro dia e depois pelos outros. Uma opção que nenhum cliente usa não
        chega ao cache."""
        self._conferir()
        nomes = [r[0] for r in self.cache.consulta(
            "SELECT DISTINCT prazo FROM clientes_credito WHERE prazo IS NOT NULL AND trim(prazo) <> ''")]
        return sorted(nomes, key=lambda n: (dias_prazo(n) or [math.inf], n))

    def numero_do_prazo(self, cliente: int) -> int | None:
        """O número do prazo (a opção de pagamento do ERP) que está no cadastro do cliente; 0 = sem prazo. None: o
        cache ainda não traz os números dos prazos (o coletor com o código anterior)."""
        if not self.cache.pronto() or self.cache.sem_prazos:
            return None
        linhas = self.cache.consulta("SELECT id_prazo FROM clientes_prazo WHERE id = ? LIMIT 1", [int(cliente)])
        return int(linhas[0][0]) if linhas else 0

    def prazo_pelo_nome(self, nome: str | None) -> tuple[int | None, str | None]:
        """(número, None) do prazo ativo do ERP com esse nome, ou (None, por que não dá). O cadastro do ERP guarda o
        número do prazo, e o painel mostra o nome; quando há mais de um prazo ativo com o mesmo nome, vale o que mais
        clientes têm no cadastro, e empate não é resolvido aqui."""
        if not self.cache.pronto() or self.cache.sem_prazos:
            return None, SEM_NUMERO_DOS_PRAZOS
        nome = " ".join(str(nome or "").split())
        if not nome:
            return None, "a decisão está sem prazo"
        linhas = self.cache.consulta(
            "SELECT p.id, (SELECT COUNT(*) FROM clientes_prazo k WHERE k.id_prazo = p.id) AS n FROM prazos_erp p "
            "WHERE p.nome = ? AND COALESCE(p.inativo, 0) = 0 ORDER BY n DESC, p.id", [nome])
        if not linhas:
            return None, f"o prazo {nome} não está entre os prazos ativos do ERP"
        if len(linhas) > 1 and linhas[0][1] == linhas[1][1]:
            return None, (f"há {len(linhas)} prazos ativos com o nome {nome} no ERP, e não dá para saber qual é: mude este "
                          "cliente pelo ERP")
        return int(linhas[0][0]), None

    def cadastro(self, cliente: int) -> dict:
        """O nome e o limite e o prazo de hoje no cadastro do cliente (o ERP). Cliente que não existe -> ValueError."""
        self._conferir()
        linhas = self.cache.consulta("SELECT c.nome, k.limite, k.prazo FROM clientes c LEFT JOIN clientes_credito k "
                                     "ON k.id = c.id WHERE c.id = ?", [cliente])
        if not linhas:
            raise ValueError(f"cliente não encontrado: {cliente}")
        nome, limite, prazo = linhas[0]
        return {"id": cliente, "nome": nome, "limite": float(limite or 0), "prazo": prazo}

    # --- a capa de análise de crédito (bi/capa_credito.py): o CNPJ e o histórico Mais Vida ----
    def cnpj_de(self, cliente) -> str | None:
        """Os 14 dígitos do CNPJ do cliente no ERP (tabela clientes_cnpj do cache). None: sem CNPJ (pessoa física), cache
        sem a tabela (o computador da empresa com o código anterior) ou dados ainda não prontos."""
        if not self.cache.pronto() or self.cache.sem_cnpj:
            return None
        try:
            cliente = int(cliente)
        except (TypeError, ValueError):
            return None
        linhas = self.cache.consulta("SELECT cnpj FROM clientes_cnpj WHERE id = ? LIMIT 1", [cliente])
        return linhas[0][0] if linhas else None

    def clientes_dos_cnpjs(self, cnpjs: list[str]) -> dict[str, list[dict]] | None:
        """Os códigos do ERP de cada CNPJ (14 dígitos), o da compra mais recente primeiro: {cnpj: [{id, nome, carteira,
        limite, prazo, ultima_compra}]}; CNPJ que não é cliente não aparece. None: o cache ainda não tem o CNPJ dos
        clientes (o computador da empresa com o código anterior)."""
        if not self.cache.pronto() or self.cache.sem_cnpj:
            return None
        cnpjs = sorted({c for c in cnpjs if c})
        if not cnpjs:
            return {}
        nomes = self.nomes_vendedores()
        credito = "" if self.cache.sem_credito else " LEFT JOIN clientes_credito l ON l.id = c.id"
        colunas = "NULL, NULL" if self.cache.sem_credito else "l.limite, l.prazo"
        linhas = self.cache.consulta(
            f"SELECT k.cnpj, c.id, c.nome, c.id_vendedor, {colunas}, (SELECT MAX(v.data) FROM vendas_clientes v "
            "  WHERE v.id_cliente = c.id AND v.tipocliente = 'CLIENTE') AS ultima "
            f"FROM clientes_cnpj k JOIN clientes c ON c.id = k.id{credito} WHERE k.cnpj IN ({_marcas(cnpjs)}) "
            "ORDER BY k.cnpj, ultima DESC NULLS LAST, c.id DESC", cnpjs)
        saida: dict[str, list[dict]] = {}
        for cnpj, i, n, v, limite, prazo, ultima in linhas:
            saida.setdefault(cnpj, []).append({"id": i, "nome": n, "carteira": nomes.get(v) if v else None,
                                               "limite": float(limite or 0), "prazo": prazo, "ultima_compra": ultima})
        return saida

    def clientes_por_id(self, ids: list[int]) -> dict[int, dict]:
        """O nome, a carteira, o limite e o prazo de hoje de cada cliente: {id: {id, nome, carteira, limite, prazo}}; o
        que não existe não aparece. Sem os dados de crédito no cache, limite 0 e prazo vazio."""
        if not self.cache.pronto():
            return {}
        ids = sorted({int(i) for i in ids if i})
        if not ids:
            return {}
        nomes = self.nomes_vendedores()
        credito = "" if self.cache.sem_credito else " LEFT JOIN clientes_credito l ON l.id = c.id"
        colunas = "NULL, NULL" if self.cache.sem_credito else "l.limite, l.prazo"
        return {i: {"id": i, "nome": n, "carteira": nomes.get(v) if v else None, "limite": float(limite or 0),
                    "prazo": prazo}
                for i, n, v, limite, prazo in self.cache.consulta(
                    f"SELECT c.id, c.nome, c.id_vendedor, {colunas} FROM clientes c{credito} "
                    f"WHERE c.id IN ({_marcas(ids)})", ids)}

    def clientes_do_cnpj(self, cnpj: str | None) -> list[dict] | None:
        """Os códigos do ERP com esse CNPJ (clientes_dos_cnpjs). None: o cache ainda não tem o CNPJ dos clientes; [] = não
        é cliente."""
        todos = self.clientes_dos_cnpjs([cnpj] if cnpj else [])
        return None if todos is None else todos.get(cnpj, [])

    def historico_mais_vida(self, cliente: int) -> dict:
        """O que a capa de análise olha no histórico do cliente na Mais Vida (a "histórico Mais Vida" do ERP), até o dia da
        extração: a pontualidade dos 12 meses (a mesma conta do parecer: pagos até TOLERANCIA dias depois do
        vencimento ÷ quitados), a última compra e os dias com compra nos últimos 90 (vendas a prazo e à vista)."""
        self._conferir()
        h = self._historico(int(cliente))
        hoje = h["hoje"]
        ultima, dias_90 = self.cache.consulta(
            "SELECT MAX(data) FILTER (WHERE data <= ?), COUNT(DISTINCT data) FILTER (WHERE data > ? AND data <= ?) "
            "FROM vendas_clientes WHERE id_cliente = ? AND tipocliente = 'CLIENTE'",
            [hoje, hoje - dt.timedelta(days=90), hoje, h["cliente"]["id"]])[0]
        return {"id": h["cliente"]["id"], "nome": h["cliente"]["nome"], "hoje": hoje, "quitados": h["quitados"],
                "pontuais": h["pontuais"], "pontualidade": h["pontualidade"], "ultima_compra": ultima,
                "dias_sem_compra": (hoje - ultima).days if ultima else None, "dias_com_compra_90": dias_90}

    # --- parecer de um limite novo ---------------------------------------------------------
    def _historico(self, cliente: int) -> dict:
        """O que a regra do parecer olha no cliente: o cadastro e o que ele tem em aberto hoje (_clientes) e os títulos
        da janela de JANELA dias que termina hoje, de qualquer vendedor. Cliente que não existe -> ValueError."""
        hoje = self.hoje()
        inicio = hoje - dt.timedelta(days=JANELA)  # a janela começa no dia seguinte
        inadimplente = hoje - dt.timedelta(days=TOLERANCIA)
        junta, pago, _, _ = self._parcelas()
        c = self._clientes([cliente], self.nomes_vendedores(), junta, pago)[0]

        # Datas de emissão digitadas no futuro (ano 7190) ficam fora do histórico; a inadimplência é de todo título
        # em aberto, como no cartão.
        na_janela = "emissao > ? AND emissao <= ?"
        (primeiro, ultimo, inad_qtd, inad_valor, venc_qtd, venc_valor, quitados, pontuais, atraso_medio, compras,
         prazo_real) = self.cache.consulta(
            "SELECT MIN(emissao) FILTER (WHERE emissao <= ?), MAX(emissao) FILTER (WHERE emissao <= ?), "
            "COUNT(*) FILTER (WHERE quitado = 0 AND vencimento < ?), "
            "COALESCE(SUM(total) FILTER (WHERE quitado = 0 AND vencimento < ?), 0), "
            "COUNT(*) FILTER (WHERE quitado = 0 AND vencimento < ? AND vencimento >= ?), "
            "COALESCE(SUM(total) FILTER (WHERE quitado = 0 AND vencimento < ? AND vencimento >= ?), 0), "
            f"COUNT(*) FILTER (WHERE quitado = 1 AND {na_janela}), "
            f"COUNT(*) FILTER (WHERE quitado = 1 AND {na_janela} AND quitacao <= vencimento + {TOLERANCIA}), "
            "AVG(datediff('day', vencimento, quitacao)) "
            f"  FILTER (WHERE quitado = 1 AND {na_janela} AND quitacao > vencimento + {TOLERANCIA}), "
            f"COALESCE(SUM(total) FILTER (WHERE {na_janela}), 0), "
            f"MEDIAN(datediff('day', emissao, vencimento)) FILTER (WHERE {na_janela}) "
            "FROM titulos_receber WHERE id_cliente = ?",
            [hoje, hoje, inadimplente, inadimplente, hoje, inadimplente, hoje, inadimplente,
             *[inicio, hoje] * 5, c["id"]])[0]
        pico_em, pico = self._pico(c["id"], inicio, hoje)
        return {"hoje": hoje, "inicio": inicio, "cliente": c, "primeiro": primeiro, "ultimo": ultimo,
                "meses_cliente": _meses(primeiro, hoje) if primeiro else None,
                "inad_qtd": inad_qtd, "inad_valor": inad_valor, "venc_qtd": venc_qtd, "venc_valor": venc_valor,
                "quitados": quitados, "pontuais": pontuais, "pontualidade": pontuais / quitados if quitados else None,
                "atraso_medio": atraso_medio, "compras": compras, "prazo_real": prazo_real,
                "pico": pico, "pico_em": pico_em}

    def _pico(self, cliente: int, inicio: dt.date, hoje: dt.date) -> tuple[dt.date | None, float]:
        """O maior saldo em aberto do cliente depois de inicio até hoje, e o dia (no empate, o mais recente). O saldo só
        sobe nos dias de emissão, então basta olhar esses dias e o dia seguinte a inicio (o que já vinha de antes).
        Pelo valor do título: o cache não tem a data das parcelas."""
        linhas = self.cache.consulta(
            "WITH t AS (SELECT emissao, quitacao, total FROM titulos_receber WHERE id_cliente = ? AND emissao <= ?), "
            "d AS (SELECT CAST(? AS DATE) AS dia UNION SELECT DISTINCT emissao FROM t WHERE emissao > ?) "
            "SELECT d.dia, SUM(t.total) AS saldo FROM d JOIN t ON t.emissao <= d.dia "
            "  AND (t.quitacao IS NULL OR t.quitacao > d.dia) "
            "GROUP BY d.dia ORDER BY saldo DESC, d.dia DESC LIMIT 1",
            [cliente, hoje, inicio + dt.timedelta(days=1), inicio])
        return linhas[0] if linhas else (None, 0.0)

    @staticmethod
    def _parecer(h: dict, pedido: float) -> dict:
        """A regra do topo do módulo sobre os números de _historico e o limite total pedido: os critérios (cada um "ok",
        "atencao" ou "bloqueio"; qualquer bloqueio dá "nao_indicado", qualquer atenção, "ressalvas"), o limite sugerido
        e o pedido ÷ o maior saldo. Não lê o cache."""
        hoje, c, pico = h["hoje"], h["cliente"], h["pico"]
        criterios = []

        def criterio(chave: str, status: str, detalhe: str) -> None:
            criterios.append({"chave": chave, "status": status, "titulo": CRITERIOS[chave], "detalhe": detalhe})

        if h["inad_qtd"]:
            criterio("inadimplencia", "bloqueio",
                     f"{_plural(h['inad_qtd'], 'título em aberto vencido', 'títulos em aberto vencidos')} há mais de "
                     f"{TOLERANCIA} dias: {_reais(h['inad_valor'])}.")
        elif h["venc_qtd"]:
            criterio("inadimplencia", "atencao",
                     f"{_plural(h['venc_qtd'], 'título vencido', 'títulos vencidos')} há até {TOLERANCIA} dias "
                     f"({_reais(h['venc_valor'])}): ainda dentro da tolerância.")
        else:
            criterio("inadimplencia", "ok", "Nenhum título vencido em aberto.")

        quitados, pontualidade = h["quitados"], h["pontualidade"]
        if quitados < MIN_QUITADOS:
            criterio("pontualidade", "atencao",
                     "Nenhum título quitado: não dá para medir." if not quitados else
                     f"Só {_plural(quitados, 'título quitado', 'títulos quitados')}: pouco para medir.")
        else:
            atraso = (f"; os atrasados foram pagos, em média, {h['atraso_medio']:.0f} dias depois do vencimento"
                      if h["atraso_medio"] is not None else "")
            texto = (f"{_pct(pontualidade)} dos títulos pagos até {TOLERANCIA} dias depois do vencimento "
                     f"({h['pontuais']} de {quitados}){atraso}.")
            if pontualidade < PONTUAL_MIN:
                criterio("pontualidade", "bloqueio", texto)
            elif pontualidade < PONTUAL_OK:
                criterio("pontualidade", "atencao", texto)
            else:
                criterio("pontualidade", "ok", texto)

        primeiro, meses = h["primeiro"], h["meses_cliente"]
        if primeiro is None:
            criterio("tempo", "atencao", "Nenhum título a receber: cliente sem compras a prazo.")
        elif meses < MESES_CLIENTE:
            criterio("tempo", "atencao", f"Primeiro título em {primeiro:%d/%m/%Y}, {_ha(meses)}: cliente novo.")
        else:
            criterio("tempo", "ok", f"Primeiro título em {primeiro:%d/%m/%Y}, {_ha(meses)}.")

        # O que o histórico sustenta: FOLGA_OK x o maior saldo, arredondado para cima. É também o limite sugerido,
        # que assim sempre passa neste critério.
        teto = math.ceil(round(FOLGA_OK * pico / ARREDONDAR, 6)) * ARREDONDAR if pico > 0 else 0
        vezes = pedido / pico if pico > 0 else None
        if pedido <= c["limite"]:
            criterio("folga", "ok", f"Não é aumento: o limite de hoje é {_reais(c['limite'])}.")
        elif vezes is None:
            criterio("folga", "bloqueio", "O cliente não teve nada em aberto nos últimos 12 meses.")
        else:
            texto = (f"O limite pedido é {f'{vezes:.1f}'.replace('.', ',')} vezes o maior saldo em aberto dos últimos "
                     f"12 meses ({_reais(pico)} em {h['pico_em']:%d/%m/%Y}); o histórico sustenta até {_reais(teto)}.")
            if pedido <= teto:
                criterio("folga", "ok", texto)
            elif vezes > FOLGA_MAX:
                criterio("folga", "bloqueio", texto)
            else:
                criterio("folga", "atencao", texto)

        if c["em_aberto"] > pedido:
            criterio("em_aberto", "atencao", f"{_reais(c['em_aberto'])}, mais que o limite pedido: o limite novo já "
                     "começaria estourado.")
        else:
            criterio("em_aberto", "ok", f"{_reais(c['em_aberto'])}, {_pct(c['em_aberto'] / pedido)} do limite pedido.")

        ultimo = h["ultimo"]
        if ultimo is None:
            criterio("recente", "atencao", "Nenhum título a receber de venda.")
        elif (hoje - ultimo).days > DIAS_SEM_COMPRA:
            criterio("recente", "atencao", f"Última compra em {ultimo:%d/%m/%Y}, há {(hoje - ultimo).days} dias: o "
                     "histórico pode não mostrar a situação de hoje.")
        else:
            criterio("recente", "ok", f"Última compra em {ultimo:%d/%m/%Y}.")

        status = {x["status"] for x in criterios}
        bloqueios = {x["chave"] for x in criterios if x["status"] == "bloqueio"}
        # Sugere o que o histórico sustenta, menos quando o problema é como o cliente paga.
        sugerido = teto if teto and not bloqueios & {"inadimplencia", "pontualidade"} else None
        return {"parecer": "nao_indicado" if "bloqueio" in status else "ressalvas" if "atencao" in status else "indicado",
                "criterios": criterios, "limite_sugerido": sugerido, "vezes": vezes}

    def analisar(self, cliente: int | str, limite_pedido: float | str,
                 permitidos: set[int] | frozenset[int] | None = None) -> dict:
        """Parecer sobre o limite total novo de um cliente, pela regra do topo do módulo. Cada critério sai "ok",
        "atencao" ou "bloqueio": qualquer bloqueio dá "nao_indicado"; qualquer atenção, "ressalvas". Vale o histórico
        inteiro do cliente (de qualquer vendedor, sem mês nem ano); a janela de JANELA dias termina hoje (a extração).
        Cliente ou limite pedido que não são números (vêm do endereço), limite sem valor positivo ou cliente que não
        existe -> ValueError. permitidos: os vendedores do acesso; cliente que não é deles -> PermissionError."""
        self._conferir()
        try:
            cliente = int(cliente)
        except (TypeError, ValueError):
            raise ValueError("escolha um cliente para analisar") from None
        if permitidos is not None and not self.no_acesso(cliente, permitidos):
            raise PermissionError(f"o cliente {cliente} não é dos vendedores do seu acesso")
        try:
            pedido = float(limite_pedido)
        except (TypeError, ValueError):
            raise ValueError("informe o limite pedido, maior que zero") from None
        if not math.isfinite(pedido) or pedido <= 0:
            raise ValueError("informe o limite pedido, maior que zero")
        h = self._historico(cliente)
        p = self._parecer(h, pedido)
        c = h["cliente"]
        avisos = []
        if self.cache.sem_parcelas:
            avisos.append("As parcelas dos títulos ainda não chegaram do computador da empresa: o que está em aberto "
                          "ainda não desconta as parcelas pagas.")
        return {
            "hoje": h["hoje"],
            # o bloqueio no ERP só aparece ao lado do parecer: a regra não olha para ele
            "cliente": {"id": c["id"], "nome": c["nome"], "carteira": c["carteira"], "prazo": c["prazo"],
                        "bloqueio": c["bloqueio"]},
            "pedido": pedido,
            "parecer": p["parecer"],
            "criterios": p["criterios"],
            "limite_sugerido": p["limite_sugerido"],
            "numeros": {
                "limite_atual": c["limite"], "em_aberto": c["em_aberto"], "qtd_abertos": c["qtd_abertos"],
                "maior_saldo": h["pico"], "maior_saldo_em": h["pico_em"], "pedido_vezes_maior_saldo": p["vezes"],
                "inadimplencia": h["inad_valor"], "titulos_inadimplentes": h["inad_qtd"],
                "pontualidade": h["pontualidade"], "quitados": h["quitados"], "quitados_pontuais": h["pontuais"],
                "atraso_medio": h["atraso_medio"], "compras_mes": h["compras"] / 12, "prazo_real": h["prazo_real"],
                "primeiro_titulo": h["primeiro"], "ultimo_titulo": h["ultimo"], "meses_cliente": h["meses_cliente"],
            },
            "regra": REGRA,
            "avisos": avisos,
        }

    # --- reanálises (bi/reanalise.py) ----------------------------------------------------------
    def retrato(self, cliente: int, pedido: float, liberado: float) -> dict:
        """O que se sabia do cliente agora, para gravar com uma reanálise: o cadastro, os cartões da página (todos os
        títulos), o que está em aberto, os 12 meses da regra e os últimos JANELA_CURTA dias, o mês a mês (os 12 meses
        completos antes do mês de hoje), as vendas e devoluções de 12 meses e o parecer do pedido e do liberado (sem o
        do liberado quando ele é 0). Tudo do cache, calculado aqui. Datas em texto (AAAA-MM-DD) e valores
        arredondados, no formato RETRATO_VERSAO. Cliente que não existe -> ValueError."""
        self._conferir()
        h = self._historico(int(cliente))
        c, hoje, inicio = h["cliente"], h["hoje"], h["inicio"]
        k = self._cartoes_titulos(" WHERE t.id_cliente = ?", [c["id"]], hoje)  # por título, como o parecer
        curto = hoje - dt.timedelta(days=JANELA_CURTA)
        na_janela = "emissao > ? AND emissao <= ?"
        quitado = f"quitado = 1 AND {na_janela}"
        (titulos, maior_atraso, graves, ponderado, meses_compra, quitados_curto, pontuais_curto, compras_curto,
         a_vencer, maior_atraso_aberto) = self.cache.consulta(
            f"SELECT COUNT(*) FILTER (WHERE {na_janela}), "
            f"MAX(datediff('day', vencimento, quitacao)) FILTER (WHERE {quitado}), "
            f"COUNT(*) FILTER (WHERE {quitado} AND quitacao > vencimento + {ATRASO_GRAVE}), "
            f"SUM(total * datediff('day', vencimento, quitacao)) FILTER (WHERE {quitado}) "
            f"  / NULLIF(SUM(total) FILTER (WHERE {quitado}), 0), "
            f"COUNT(DISTINCT strftime(emissao, '%Y-%m')) FILTER (WHERE {na_janela}), "
            f"COUNT(*) FILTER (WHERE {quitado}), "
            f"COUNT(*) FILTER (WHERE {quitado} AND quitacao <= vencimento + {TOLERANCIA}), "
            f"COALESCE(SUM(total) FILTER (WHERE {na_janela}), 0), "
            "COALESCE(SUM(total) FILTER (WHERE quitado = 0 AND vencimento >= ?), 0), "
            "MAX(datediff('day', vencimento, ?)) FILTER (WHERE quitado = 0 AND vencimento < ?) "
            "FROM titulos_receber WHERE id_cliente = ?",
            [*[inicio, hoje] * 6, *[curto, hoje] * 3, hoje, hoje, hoje, c["id"]])[0]
        meses = _ultimos_meses(hoje)
        por_mes = {m: r for m, *r in self.cache.consulta(
            "SELECT strftime(emissao, '%Y-%m'), SUM(total), COUNT(*), COUNT(*) FILTER (WHERE quitado = 1), "
            f"COUNT(*) FILTER (WHERE quitado = 1 AND quitacao > vencimento + {TOLERANCIA}) "
            "FROM titulos_receber WHERE id_cliente = ? AND emissao >= ? AND emissao < ? GROUP BY 1",
            [c["id"], meses[0], hoje.replace(day=1)])}
        mes_a_mes = []
        for m in meses:
            valor, n, quitados, atrasados = por_mes.get(f"{m:%Y-%m}", (0.0, 0, 0, 0))
            mes_a_mes.append({"mes": f"{m:%Y-%m}", "compras_valor": _arred(valor), "titulos": n, "quitados": quitados,
                              "quitados_com_atraso": atrasados})

        # O cadastro: a rede e o detalhe podem faltar num cache de versão anterior.
        cidade = uf = area = segmento = inativo = cadastro = rede = None
        if not self.cache.sem_detalhe:
            linhas = self.cache.consulta("SELECT cidade, uf, area, segmento, inativo, data_cadastro FROM clientes_detalhes "
                                         "WHERE id = ?", [c["id"]])
            if linhas:
                cidade, uf, area, segmento, inativo, cadastro = linhas[0]
        if not self.cache.sem_rede:
            linhas = self.cache.consulta("SELECT rede FROM clientes_rede WHERE id = ?", [c["id"]])
            rede = linhas[0][0] if linhas else None
        carteira = self.cache.consulta("SELECT id_vendedor FROM clientes WHERE id = ?", [c["id"]])[0][0]
        # Vendas a prazo e à vista; só as do cadastro de clientes (o código de um funcionário pode ser o de um cliente).
        venda, dias_venda, produtos = self.cache.consulta(
            "SELECT COALESCE(SUM(valor), 0), COUNT(DISTINCT data), COUNT(DISTINCT id_produto) FROM vendas_clientes_itens "
            "WHERE id_cliente = ? AND tipocliente = 'CLIENTE' AND data > ? AND data <= ?", [c["id"], inicio, hoje])[0]
        devolvido = self.cache.consulta(
            "SELECT COALESCE(SUM(valor), 0) FROM devolucoes_clientes_itens WHERE id_cliente = ? AND tipocliente = 'CLIENTE' "
            "AND NOT COALESCE(cancelada, FALSE) AND data > ? AND data <= ?", [c["id"], inicio, hoje])[0][0]

        pp = self._parecer(h, pedido)
        pl = self._parecer(h, liberado) if liberado > 0 else None
        b = c["bloqueio"]  # None: o bloqueio ainda não tinha chegado do computador da empresa
        return {
            "versao": RETRATO_VERSAO,
            "cliente": {"id": c["id"], "nome": c["nome"]},
            "dados_ate": self.cache.info.get("extraido_em"),
            "hoje": _iso(hoje),
            "sem_parcelas": bool(self.cache.sem_parcelas),
            "cadastro": {
                "limite": _arred(c["limite"]), "prazo": c["prazo"], "prazo_dias": dias_prazo(c["prazo"]),
                "id_vendedor_carteira": carteira or None, "carteira": c["carteira"], "cidade": cidade, "uf": uf,
                "area": area, "segmento": segmento, "rede": rede, "inativo": None if inativo is None else bool(inativo),
                "data_cadastro": _iso(cadastro), "meses_cadastro": _meses(cadastro, hoje) if cadastro else None,
                # o bloqueio no cadastro do ERP naquele dia (a observação de um bloqueio antigo costuma ficar)
                "bloqueado_no_erp": None if b is None else b["bloqueado"],
                "data_do_bloqueio_no_erp": _iso(b["data"]) if b else None,
                "observacao_do_bloqueio_no_erp": b["observacao"] if b else None,
            },
            "historico": {  # os cartões da página, com todos os títulos do cliente
                "compras_valor": _arred(k["valor"]), "compras_qtd": k["quantidade"], "ticket_medio": _arred(k["ticket"]),
                "quitados": k["quitados"], "quitados_com_atraso": k["quitados_atrasados"],
                "pontualidade": _arred(k["pontualidade"], 4), "inadimplencia": _arred(k["inadimplencia"]),
                "primeiro_titulo": _iso(h["primeiro"]), "ultimo_titulo": _iso(h["ultimo"]),
                "meses_cliente": h["meses_cliente"], "dias_sem_compra": (hoje - h["ultimo"]).days if h["ultimo"] else None,
            },
            "aberto_hoje": {
                "titulos": c["qtd_abertos"], "valor_dos_titulos": _arred(c["titulos_abertos"]),
                "pago_em_parcelas": _arred(c["pago_parcelas"]), "em_aberto": _arred(c["em_aberto"]),
                "limite_restante": _arred(c["restante"]), "uso_do_limite": _arred(c["usado"], 4),
                "a_vencer": _arred(a_vencer), "vencidos_ate_7_dias": h["venc_qtd"],
                "vencidos_ate_7_dias_valor": _arred(h["venc_valor"]), "inadimplentes": h["inad_qtd"],
                "inadimplencia": _arred(h["inad_valor"]), "maior_atraso_dias": maior_atraso_aberto,
            },
            "ultimos_12_meses": {
                "titulos": titulos, "compras_valor": _arred(h["compras"]), "compras_mes": _arred(h["compras"] / 12),
                "ticket_medio": _arred(h["compras"] / titulos) if titulos else None, "meses_com_compra": meses_compra,
                "quitados": h["quitados"], "quitados_pontuais": h["pontuais"],
                "pontualidade": _arred(h["pontualidade"], 4), "atraso_medio_dos_atrasados": _arred(h["atraso_medio"], 1),
                "atraso_ponderado_dias": _arred(ponderado, 1), "maior_atraso_dias": maior_atraso,
                "atraso_grave_dias": ATRASO_GRAVE, "quitados_com_atraso_grave": graves,
                "prazo_real_dias": _arred(h["prazo_real"], 1), "maior_saldo": _arred(h["pico"]),
                "maior_saldo_em": _iso(h["pico_em"]),
            },
            "ultimos_3_meses": {
                "dias": JANELA_CURTA, "compras_valor": _arred(compras_curto), "quitados": quitados_curto,
                "quitados_pontuais": pontuais_curto,
                "pontualidade": _arred(pontuais_curto / quitados_curto, 4) if quitados_curto else None,
            },
            "mes_a_mes": mes_a_mes,
            "vendas_12_meses": {
                "venda_bruta": _arred(venda), "devolucoes": _arred(devolvido),
                "taxa_devolucao": _arred(devolvido / venda, 4) if venda else None, "dias_com_venda": dias_venda,
                "produtos": produtos,
            },
            "parecer": {"regra": dict(REGRA), "pedido": _resumo_parecer(pp, pedido),
                        "liberado": _resumo_parecer(pl, liberado) if pl else None},
        }

    def perfil(self, cliente: int, novo_limite: float | None = None) -> dict:
        """Os números de hoje do cliente, com as chaves de perfil_do_retrato, para achar as reanálises parecidas.
        novo_limite: o limite pedido agora (entra como pedido ÷ maior saldo)."""
        self._conferir()
        h = self._historico(int(cliente))
        c = h["cliente"]
        return {"cliente": {"id": c["id"], "nome": c["nome"]}, "pontualidade_12m": h["pontualidade"],
                "compras_mes_12m": h["compras"] / 12, "maior_saldo_12m": h["pico"], "meses_cliente": h["meses_cliente"],
                "inadimplencia": h["inad_valor"],
                "pedido_vezes_maior_saldo": novo_limite / h["pico"] if novo_limite and h["pico"] > 0 else None}

    def depois(self, itens: list[tuple[int, dt.date, float]]) -> list[dict]:
        """O que aconteceu com o cliente depois de cada reanálise (cliente, dia do registro, limite liberado), pelos
        títulos de hoje: os emitidos depois do dia (quantos e quanto) e, dos que venceram há mais de TOLERANCIA dias,
        quantos foram pagos em dia (quem não pagou continua na conta); a inadimplência de hoje (todos os títulos); o
        maior saldo em aberto depois do dia contra o liberado; e o limite e o prazo do cadastro de hoje."""
        self._conferir()
        hoje = self.hoje()
        vencido = hoje - dt.timedelta(days=TOLERANCIA)
        ids = sorted({i for i, _, _ in itens})
        cadastro = {i: (limite, prazo) for i, limite, prazo in self.cache.consulta(
            f"SELECT id, limite, prazo FROM clientes_credito WHERE id IN ({_marcas(ids)})", ids)} if ids else {}
        depois_de = "emissao > ? AND emissao <= ?"
        saida = []
        for cliente, dia, liberado in itens:
            n, valor, vencidos, em_dia, inad_qtd, inad_valor = self.cache.consulta(
                f"SELECT COUNT(*) FILTER (WHERE {depois_de}), COALESCE(SUM(total) FILTER (WHERE {depois_de}), 0), "
                f"COUNT(*) FILTER (WHERE {depois_de} AND vencimento < ?), "
                f"COUNT(*) FILTER (WHERE {depois_de} AND vencimento < ? AND quitado = 1 "
                f"  AND quitacao <= vencimento + {TOLERANCIA}), "
                "COUNT(*) FILTER (WHERE quitado = 0 AND vencimento < ?), "
                "COALESCE(SUM(total) FILTER (WHERE quitado = 0 AND vencimento < ?), 0) "
                "FROM titulos_receber WHERE id_cliente = ?",
                [dia, hoje, dia, hoje, dia, hoje, vencido, dia, hoje, vencido, vencido, vencido, cliente])[0]
            pico_em, pico = self._pico(cliente, dia, hoje) if dia < hoje else (None, 0.0)
            limite, prazo = cadastro.get(cliente, (None, None))
            saida.append({
                "dias_desde": max(0, (hoje - dia).days), "titulos_emitidos": n, "valor_emitido": _arred(valor),
                "vencidos_ha_mais_de_7_dias": vencidos, "pagos_em_dia": em_dia,
                "pontualidade": _arred(em_dia / vencidos, 4) if vencidos else None,
                "titulos_inadimplentes_hoje": inad_qtd, "inadimplencia_hoje": _arred(inad_valor),
                "maior_saldo": _arred(pico), "maior_saldo_em": _iso(pico_em),
                "uso_maximo_do_liberado": _arred(pico / liberado, 4) if liberado > 0 and pico_em else None,
                "limite_no_cadastro_hoje": _arred(limite), "prazo_no_cadastro_hoje": prazo,
            })
        return saida


def _resumo_parecer(p: dict, valor: float) -> dict:
    """O parecer de um valor, para o retrato: o resultado, o sugerido, o valor ÷ o maior saldo e os critérios."""
    return {"valor": _arred(valor), "parecer": p["parecer"], "limite_sugerido": _arred(p["limite_sugerido"]),
            "vezes_maior_saldo": _arred(p["vezes"], 3),
            "criterios": [{"chave": x["chave"], "status": x["status"], "detalhe": x["detalhe"]} for x in p["criterios"]]}
