"""Indicadores das campanhas e dos objetivos da página Gestão: o que cada um mede e como a conta é feita.

De onde vêm os números: as contas usam as vendas, as devoluções e os pedidos de venda de todos os vendedores, do
início da campanha até o fim dela ou até a data dos dados (o último dia com venda na cópia do banco), o que vier
primeiro. Venda em R$ e em quantidade segue a regra de valor da página Metas: a venda menos a devolução que desconta
(motivo marcado em Configurações; a devolução cancelada fica fora quando a configuração manda ignorar), sem os
produtos marcados como "não conta" e com os produtos equivalentes somados num só (view faturamento, em
bi/assistente.py). A venda conta para o vendedor da nota; só a efetividade e a lista de ativos da cobertura olham a
carteira (o vendedor que está no cadastro do cliente). Os filtros de produto (produtos, linhas, categorias, grupo) e
de cliente (UF, segmento, área) são escolhidos em cada campanha; os de cliente valem pelo cadastro de hoje (a única
exceção é a lista de ativos da cobertura, abaixo).

Positivação: clientes diferentes que compraram no período, cada um contado uma vez, pelo vendedor da nota. Só conta
comprador do tipo CLIENTE (venda a funcionário, fornecedor ou produtor não conta) e só com venda de produto que
conta: quem levou apenas produto "não conta" fica fora. A devolução não tira o cliente da conta. Com filtro de
produto, só quem comprou aqueles produtos. A página Metas e o painel de desempenho contam de outro jeito: lá vale
qualquer nota, de qualquer tipo de comprador e de qualquer produto; por isso o mesmo vendedor pode ter um número um
pouco maior nessas telas. Exemplo: 98 clientes, mais 1 funcionário e 1 cliente que só levou produto "não conta",
podem dar 98 na campanha e 100 na página Metas. A meta é em clientes ou em % da base (a cobertura, abaixo); a
"Cobertura da carteira" de antes (% da carteira) ficou só nas campanhas antigas. Quando a campanha conta todos os
clientes, a cobertura vem junto, ao lado da positivação (_expressoes, medir).

Cobertura da carteira (% da base): clientes que o vendedor atendeu ÷ clientes ativos da carteira dele no início do
período. Em cima entram todos os clientes (tipo CLIENTE) para quem ele vendeu no período, estejam ou não na lista de
ativos; por isso o % pode passar de 100%. Embaixo fica a lista de ativos do primeiro dia, que não muda: quem é
cadastrado ou reativado depois não entra, e quem é inativado depois continua. Período de até 31 dias (fixo no
código): um % só. Período maior: um % para cada mês do calendário (com os dias do período que caem nele), e o
resultado é a média desses %; na campanha, todos os meses usam a lista do início; na base de trimestre, semestre ou
ano, cada mês usa a lista do seu primeiro dia. Os dois números mostrados ao lado (atendidos e ativos) somam os meses
e, divididos, não dão a média. Vendedor sem número de ativos em algum mês fica sem o % no período inteiro. No total
da equipe, somam-se os atendidos e os ativos de cada vendedor: o cliente atendido por dois vendedores entra duas
vezes em cima (_cobertura, meses_cobertura).

Cobertura — lista de clientes ativos: desde o primeiro dia do histórico da carteira (15/09/2026, bi/carteira.py), a
lista de um dia são os clientes com cadastro ativo naquele dia, na carteira do vendedor naquele dia, sem "PEDIDO
BLOQUEADO" no nome. Antes dessa data não há lista: o número de ativos é a META CLIENTE do vendedor na planilha de
metas, no mês do dia da lista. O filtro de produto vale só em cima (nos atendidos). O filtro de cliente (UF,
segmento, área): com o histórico, vale embaixo pelo que o cliente tinha naquele dia e em cima pelo cadastro de hoje;
com a planilha não dá para aplicar, e o mês fica sem número (sai um aviso). Vendedor fora da planilha naquele mês
também fica sem número (sai um aviso). Enquanto o histórico da carteira não chega do computador da empresa, a
cobertura desses dias fica aguardando.

Mix médio: para cada cliente, conta quantos produtos diferentes da campanha ele levou; soma todos os clientes e
divide pelos clientes positivados (os que compraram qualquer produto que conta, não só os da campanha). O filtro de
produto vale só em cima; sem produto escolhido, contam todos. Só comprador do tipo CLIENTE, pelo vendedor da nota.
Exemplo: 4 clientes compraram; 2 levaram 3 produtos da campanha e 2 não levaram nenhum: 6 ÷ 4 = 1,5 produto por
cliente. No total da equipe, o cliente atendido por dois vendedores conta uma vez só (_expressoes).

Efetividade — a conta: é a média da efetividade de cada dia do período. A de um dia = pedidos de venda na rota do
dia ÷ visitas esperadas no dia. Conta para o vendedor da carteira do cliente (não para quem fez o pedido), sempre
pela carteira, pela área, pela frequência de compra e pela situação (ativo ou inativo) que estão no cadastro hoje,
mesmo quando o período já passou ou é a base da campanha. Dia sem nenhuma visita esperada (o fim de semana, por
exemplo) fica fora da média. Os dois números mostrados ao lado (pedidos na rota e visitas esperadas) somam só os dias
com visita e, divididos, não dão a média: segunda com 2 de 4 (50%) e terça com 9 de 10 (90%) dão média de 70%, e não
11 ÷ 14 = 78,6%. No total da equipe, somam-se os pedidos e as visitas de todos os vendedores em cada dia, e depois se
tira a média dos dias. A meta é em % (80 = 80%). Só aceita filtro de cliente (UF, segmento, área). Os dias de
atendimento de cada área são os de hoje em Gestão › Configurar (_efetividade, _media_dos_dias).

Efetividade — visitas esperadas: pode ser visitado o cliente da carteira do vendedor que está ativo, sem "PEDIDO
BLOQUEADO" no nome, e cuja área tem dia de atendimento marcado. Em cada semana (de domingo a sábado) ele tem uma
visita, conforme a frequência de compra (o campo Rede do cadastro: SEMANAL, QUINZENAL ou MENSAL):
- semanal: toda semana;
- quinzenal: só se não comprou nos 7 dias antes do dia marcado;
- mensal: só se não comprou nos 21 dias antes do dia marcado.
Na área com mais de um dia, os 7 e os 21 dias contam antes do primeiro dia marcado da semana. Os 7 e os 21 dias são
fixos no código. Rede vazia ou com outro nome conta como semanal (sai um aviso com a quantidade). "Comprou", aqui, é
ter pedido de venda válido, com qualquer vendedor e em qualquer dia, mesmo fora da rota; não é a nota. O quinzenal ou
o mensal que não estava previsto e faz pedido no dia marcado entra nas visitas desse dia, como atendido. Cliente sem
área, ou em área que ainda não tem os dias cadastrados, fica fora da conta (pedidos e visitas) e é contado no aviso;
cliente de área marcada como não atendida fica fora sem aviso.

Efetividade — pedidos que contam: pedido de venda (PEDIDOVENDAS do tipo PEDIDOVENDA) não cancelado, de comprador do
tipo CLIENTE, feito num dia de atendimento marcado para a área do cliente (isso é estar "na rota"). Vale o pedido
feito por qualquer vendedor: ele conta para o vendedor da carteira. Conta cada pedido, não cada cliente: dois pedidos
do mesmo cliente no mesmo dia contam 2. Pedido feito em dia que não é o da área do cliente (fora da rota) não entra
em cima. Pedido na rota de cliente inativo ou com "PEDIDO BLOQUEADO" no nome entra em cima sem ter visita embaixo.
Por causa dos pedidos repetidos e dos pedidos de inativos ou bloqueados, um dia pode passar de 100%. Pedido na rota
num dia em que o vendedor não tem nenhuma visita esperada não entra, porque esse dia fica fora da média.

Efetividade — área com mais de um dia: os dias marcados são os dias em que o vendedor pode atender, e a semana (de
domingo a sábado) conta como um dia só. O cliente tem uma visita na semana; ela está atendida se ele fez pedido em
qualquer um dos dias marcados, e entra na conta, com ou sem pedido, no último dia marcado da semana. Contam os
pedidos do primeiro dia marcado em que ele pediu; pedidos em outros dias da mesma semana não somam. Exemplo: área de
segunda a sexta com 10 clientes semanais; 6 pedem na segunda, 3 na quarta e 1 não pede: a sexta entra com 9 ÷ 10 =
90%, e os outros dias da semana não têm visita dessa área. A semana entra inteira no período em que cai o último dia
marcado dela: se a campanha começa na quarta, os pedidos de segunda e terça dessa semana contam; se a campanha (ou a
data dos dados) termina antes do último dia marcado, a semana inteira fica fora, mesmo com pedidos feitos.

Efetividade — feriado e rota adiantada: a conta não consulta o calendário de feriados. O dia de atendimento que cai
num feriado entra como um dia comum, com as visitas esperadas dele; se os clientes não pedem nesse dia, ele entra na
média com efetividade baixa ou zero. Rota adiantada ou atrasada: o pedido feito fora do dia marcado não entra em
cima. Para o cliente semanal, a visita continua esperada no dia marcado e fica sem pedido. Para o quinzenal e o
mensal, o pedido adiantado conta como compra nos 7 ou 21 dias antes, e a visita daquela semana deixa de ser
esperada; o pedido atrasado (depois do dia marcado) deixa a visita da semana sem pedido e tira a visita das semanas
seguintes que ficarem dentro dos 7 ou 21 dias. Na área com mais de um dia marcado, o pedido em qualquer dia marcado
vale. Essas duas situações explicam uma efetividade mais baixa em semana de feriado. O fim de semana só fica fora
quando o vendedor não tem área com sábado ou domingo marcado.

Frequência: para cada cliente, conta em quantas semanas ele comprou; soma todos os clientes e divide pelos clientes
positivados (os que compraram no período). A semana vai de domingo a sábado e é cortada na virada do mês: a semana
dividida entre dois meses conta como duas, se houve compra nas duas partes. "Comprou", aqui, é ter nota de venda (não
o pedido), pelo vendedor da nota, de comprador do tipo CLIENTE e de produto que conta. Com filtro de produto, a conta
inteira olha só esses produtos: semanas com compra deles ÷ clientes que os compraram. Exemplo: um cliente comprou em
3 semanas e outro em 1: 4 ÷ 2 = 2,0 semanas por cliente. No total da equipe, o cliente atendido por dois vendedores
conta uma vez só (_expressoes, _SEMANA).

Preço médio: o preço médio de um produto é a venda líquida ÷ a quantidade líquida dele no período (já sem as
devoluções que descontam), pelo vendedor da nota, para qualquer tipo de comprador. Os produtos (até 30) e o
preço-alvo de cada um, em R$ por unidade, são escolhidos na campanha; só aceita filtro de cliente. Na campanha, o %
da meta de cada vendedor é o aumento de preço feito ÷ o aumento pedido, do preço dele na base até o preço-alvo.
Exemplo: base R$ 10, alvo R$ 20, agora R$ 15: (15 − 10) ÷ (20 − 10) = 50%. Com vários produtos, somam-se os aumentos
em R$, nas quantidades vendidas agora: feito = (preço de agora − preço da base) × quantidade; pedido = (preço-alvo −
preço da base) × quantidade. A meta própria de um vendedor troca o preço-alvo dele nos produtos em que ela existe. O
% não tem teto nem piso: pode passar de 100% (preço acima do alvo) e pode ficar negativo (preço abaixo do preço da
base) (_precos, progresso_preco, alvos_do_vendedor).

Preço médio — casos especiais, equipe e objetivo: produto sem preço na base (o vendedor não vendeu na base) ou sem
venda agora fica fora da conta do vendedor. Produto que na base já estava no preço-alvo ou acima não pede aumento: só
entra se o preço de agora cair abaixo do alvo, e então a perda, em R$, desconta do aumento feito. Se nenhum produto
pede aumento, o % é o de manter o alvo: 100% se nada caiu, menos que isso se algum caiu. Vendedor sem nenhum produto
na conta fica sem %. Na equipe e na barra da campanha, somam-se em R$ os aumentos feitos e os pedidos de todos os
vendedores, cada um com o alvo dele; se ninguém tinha aumento a fazer, vale a média do % de manter
(progresso_preco_juntos). No objetivo, que não tem base, o número é um índice: o que a equipe vendeu ÷ o que teria
vendido, nas mesmas quantidades, nos preços-alvo (100% = vendeu no preço-alvo; acima disso, vendeu mais caro).

Personalizada: junta uma medida e uma forma. Combinações aceitas: faturamento e volume no total, por cliente ou em
crescimento; clientes em crescimento (clientes no total é a Positivação; "% da carteira" só nas campanhas antigas);
produtos só no total. Faturamento: venda líquida em R$, como na página Metas, de qualquer tipo de comprador. Volume:
quantidade vendida menos a devolvida que desconta, na unidade dos produtos (a campanha exige produtos de uma unidade
só). Produtos: produtos diferentes vendidos. Por cliente: faturamento ou volume ÷ clientes positivados, só com
compradores do tipo CLIENTE em cima e embaixo. "% da carteira" (antiga): clientes ativos da carteira de hoje do
vendedor que compraram, com qualquer vendedor, ÷ clientes ativos da carteira de hoje; aqui o "PEDIDO BLOQUEADO" não é
tirado. Faturamento, volume e mix das campanhas de antes são Personalizada no total (COMBINACOES, _expressoes).

Personalizada — crescimento: só existe nos objetivos (na campanha, crescer X% é a meta Percentual sobre a base). O
resultado é o valor do período (R$, quantidade ou clientes), não uma taxa. A meta é o valor do período de comparação
× (1 + X%), e o % da meta é o resultado ÷ essa meta. Exemplo: comparação de R$ 100.000 e meta de +10% dão meta de
R$ 110.000; com R$ 104.500 vendidos, o % da meta é 95%. O período de comparação é escolhido no objetivo: o período
anterior (objetivo de meses cheios: os mesmos meses logo antes; senão, o mesmo número de dias logo antes do início)
ou o mesmo período do ano anterior. Sem venda no período de comparação não há meta. Enquanto o objetivo corre, o
resultado até a data dos dados é comparado com o período de comparação inteiro, e a situação usa o ritmo
(periodo_base, total_equipe).

Base de clientes (novos, recuperados, nunca compraram): em "Quem conta" a campanha escolhe todos os clientes ou só
uma parte: novos (nenhuma compra antes do início); recuperados (já compraram, mas a última compra foi N dias ou mais
antes do início; N é escolhido na campanha, de 1 a 730, e o padrão é 90); quem nunca tinha comprado, ou quem já
comprava, os produtos da campanha antes do início (exige escolher produtos). Vale para a positivação em clientes, o
mix médio, a frequência e a Personalizada no total e por cliente; a efetividade, o preço médio, a % da base, a % da
carteira e o crescimento contam sempre todos. "Compra antes" é qualquer nota do cliente (tipo CLIENTE), com qualquer
vendedor; em novos e recuperados vale qualquer produto, até os "não conta". Na base da campanha, "antes do início" é
antes do começo do período da base. O histórico de compras começa no início do cache ([cache] inicio): compra mais
antiga não é vista. Com uma parte dos clientes escolhida, só entra comprador do tipo CLIENTE, também no faturamento e
no volume (_base, normalizar).

Base da campanha (período fechado): a base de cada vendedor é o mesmo indicador medido inteiro no último período
fechado que termina antes do início da campanha. O tamanho é escolhido na campanha: semana (de segunda a domingo),
quinzena (do dia 1 ao 15 ou do 16 ao fim do mês), mês, trimestre, semestre ou ano do calendário. Exemplo: a campanha
que começa em 02/12/2026 com base de um mês usa novembro inteiro; com base de uma semana, usa de 23/11 a 29/11. Nas
campanhas antigas, a base é um período do mesmo tamanho da campanha, logo antes do início (janela_fechada,
janela_base).

Situação e ritmo: a situação compara o % da meta com o esperado até agora. O ritmo é a parte dos dias úteis da
campanha que já passou, pelo calendário da região do vendedor (feriados e peso do sábado vêm de Configurações). Há
três jeitos, conforme o indicador:
- os que acumulam (positivação em clientes, faturamento, volume, produtos e crescimento; "soma"): esperado = meta ×
  ritmo. Com 100% da meta ou mais: "batida", mesmo com a campanha em andamento. Senão: "no ritmo" se alcançou o
  esperado, "atenção" a partir de 90% do esperado, "abaixo" se menos. Têm projeção (resultado ÷ dias úteis passados ×
  dias úteis da campanha) e quanto falta por dia útil;
- as médias que crescem com o período (frequência e positivação em % da base; "acumula_taxa"): a mesma situação pelo
  ritmo, sem projeção nem falta por dia;
- as outras médias e percentuais (mix médio, efetividade, preço médio, por cliente, % da carteira; "taxa"): comparam
  direto com a meta, sem ritmo. Com 100% da meta ou mais: "no ritmo" com a campanha em andamento e "batida" só
  quando ela fecha. Senão: "atenção" a partir de 90% da meta, "abaixo" se menos. Arredonda a 0,1% (99,97% conta como
  100%).
Os 90% são fixos no código. Depois do fim, o esperado é a meta inteira; antes do início, a situação é "no ritmo".

Ritmo — diferença para a página Metas: nas campanhas e nos objetivos, os dias úteis passados contam até a data dos
dados (o último dia com venda na cópia do banco), que inclui o dia da cópia quando ela já traz notas desse dia. Na
página Metas, contam até o dia útil antes da cópia. Por isso a situação, o esperado e a projeção podem ser diferentes
nas duas telas no mesmo dia. Exemplo: período de 20 dias úteis e cópia de quarta de manhã, já com as primeiras notas
de quarta: a página Metas conta 9 dias (45%) e a campanha conta 10 (50%); um vendedor com 46% da meta aparece "no
ritmo" na página Metas e em "atenção" na campanha, e a projeção da campanha divide o resultado por 10 dias, não por
9 (calendario_periodo; na página Metas, dia_do_ritmo em bi/metas.py).

Total da equipe: na campanha, a linha da equipe junta os vendedores que a pessoa vê. Nos indicadores que acumulam, o
total é a soma do resultado de cada vendedor: na positivação e nos produtos distintos, o que é comum a dois
vendedores entra duas vezes (o número sem repetir vem à parte, em "distintos"). Nas médias (mix médio, frequência,
por cliente), a conta é refeita com todos os vendedores juntos, sem repetir cliente. Na efetividade, somam-se os
pedidos e as visitas de todos em cada dia e tira-se a média dos dias. Na cobertura, somam-se os atendidos e os
ativos de cada um. No preço médio, somam-se os aumentos em R$. No objetivo, o indicador é o da equipe, sem repetir
cliente entre os vendedores, contra a meta da equipe (_total, total_equipe).

Números fixos e números escolhidos: são fixos no código os 7 e os 21 dias do quinzenal e do mensal, os 31 dias que
separam a cobertura de um % só da média dos meses, os 90% da "atenção", o máximo de 30 produtos no preço médio e o
dia 15/09/2026 como começo do histórico da carteira. São escolhidos em cada campanha ou objetivo: o indicador, o
período, os filtros de produto e de cliente, quem conta (com os dias sem compra do recuperado, padrão 90), a meta em
clientes ou em % da base, os produtos e os preços-alvo, a meta própria de um vendedor, o tamanho da base e o período
de comparação do crescimento (padrão: o período anterior). Vêm de Gestão › Configurar os dias de atendimento de cada
área. Vêm do cadastro do ERP a carteira, a área, o segmento e a frequência de compra (Rede) do cliente. Vêm de
Configurações os feriados locais, o peso do sábado, os produtos "não conta", os equivalentes e os motivos de
devolução que descontam.
"""
from __future__ import annotations

import datetime as dt
import unicodedata
from collections import Counter

from .metas import indicador as bloco_soma, status as status_soma
from .projecoes import NOME_EQUIPE, Projetor

# Filtro -> coluna da view faturamento (e da tabela produtos ou clientes, conforme o filtro).
FILTROS = {"produtos": "id_produto", "linhas": "linha", "categorias": "categoria", "grupos": "grupo",
           "ufs": "uf", "segmentos": "segmento", "areas": "area"}
FILTROS_PRODUTO = ("produtos", "linhas", "categorias", "grupos")
FILTROS_CLIENTE = ("ufs", "segmentos", "areas")

TIPOS = {
    "positivacao": "Positivação", "mix_medio": "Mix médio", "efetividade": "Efetividade",
    "frequencia": "Frequência", "preco_medio": "Preço médio", "personalizada": "Personalizada",
}
LEGADOS = {"faturamento": ("faturamento", "total"), "volume": ("volume", "total"), "mix": ("produtos", "total")}
MEDIDAS = {"faturamento": "Faturamento", "volume": "Volume", "clientes": "Clientes", "produtos": "Produtos"}
FORMAS = {"total": "Total", "por_cliente": "Por cliente", "pct_carteira": "% da carteira", "crescimento": "Crescimento"}
COMBINACOES = {  # medida -> formas aceitas (clientes no total é a Positivação)
    "faturamento": ("total", "por_cliente", "crescimento"),
    "volume": ("total", "por_cliente", "crescimento"),
    "clientes": ("total", "pct_carteira", "crescimento"),
    "produtos": ("total",),
}
COMPARAR = {"periodo_anterior": "o período anterior", "ano_anterior": "o mesmo período do ano anterior"}
PERIODOS_BASE = {"semana": "Semana", "quinzena": "Quinzena", "mes": "Mês", "trimestre": "Trimestre",
                 "semestre": "Semestre", "ano": "Ano"}  # a janela da base de uma campanha (janela_fechada)
BASES = {
    "todos": "todos os clientes", "novos": "clientes novos (sem compra antes do início)",
    "recuperados": "clientes recuperados", "nunca_compraram": "quem nunca tinha comprado os produtos da campanha",
    "ja_compraram": "quem já comprava os produtos da campanha",
}
BASES_COM_PRODUTO = ("nunca_compraram", "ja_compraram")
DIAS_SEM_COMPRA = 90
MAX_DIAS_SEM_COMPRA = 730
MAX_PRODUTOS_PRECO = 30
# A meta da positivação: em clientes ou em % da base (a cobertura).
META_EM = {"clientes": "clientes", "pct_base": "% da base"}
# Cobertura (_cobertura). A lista de clientes ativos de um dia vem do histórico da carteira (bi/carteira.py) desde o
# primeiro dia conferido (a semeadura de 15/09/2026); antes, da META CLIENTE da planilha de metas (os ativos do começo
# do mês). Sem o histórico no cache, as listas desde HISTORICO_DESDE esperam os dados (a base não é gravada com a planilha).
HISTORICO_DESDE = dt.date(2026, 9, 15)
MAX_DIAS_UM_MES = 31  # período de até 31 dias: uma cobertura só, com a lista do primeiro dia
FONTES = {"historico": "o histórico da carteira", "planilha": "a META CLIENTE da planilha de metas"}
ABERTURAS = {"area": "Área comercial", "segmento": "Segmento", "produto": "Produto"}
MAX_ABERTURA = 50
SEM_DIA = "ficaram fora da efetividade: estão em áreas sem dia de atendimento (veja Gestão › Configurar)"
# Frequência de compra do cliente (o campo REDE do cadastro) -> de quantas em quantas semanas ele compra. Na
# efetividade, o quinzenal só é visita esperada sem compra nos 7 dias antes do primeiro dia marcado da semana; o
# mensal, sem compra nos 21 dias antes (ou, nos dois, se compra num dia marcado).
FREQUENCIAS = {"SEMANAL": 1, "QUINZENAL": 2, "MENSAL": 4}
MAX_SEMANAS = max(FREQUENCIAS.values())


def semanas_da_frequencia(texto) -> int | None:
    """"SEMANAL" -> 1, "Quinzenal" -> 2, "MENSAL" -> 4; o resto (vazio, outra coisa) -> None, que conta como semanal."""
    if not isinstance(texto, str):
        return None
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().upper().strip()
    return FREQUENCIAS.get(t)


def _marcas(valores) -> str:
    return ",".join("?" * len(valores))


def _onde(filtros: dict, chaves=tuple(FILTROS), prefixo: str = "") -> tuple[list[str], list]:
    onde, params = [], []
    for chave in chaves:
        valores = filtros.get(chave)
        if valores:
            onde.append(f"{prefixo}{FILTROS[chave]} IN ({_marcas(valores)})")
            params += list(valores)
    return onde, params


def _redondo(v):
    if isinstance(v, float):
        return round(v, 2) if abs(v) >= 100 else round(v, 4)
    return v


def _div(a, b):
    return a / b if b else None


# --- o que a campanha mede --------------------------------------------------------------------
def normalizar(metrica, parametros=None) -> tuple[str, dict]:
    """O tipo e os parâmetros como ficam gravados. Aceita as métricas de antes (faturamento, volume, mix), que viram
    Personalizada, e Personalizada de clientes no total, que é a Positivação. Levanta ValueError (a IA lê e corrige)."""
    metrica = str(metrica or "").strip().lower()
    p = dict(parametros or {}) if isinstance(parametros or {}, dict) else None
    if p is None:
        raise ValueError("parametros deve ser um objeto")
    if metrica in LEGADOS:
        medida, forma = LEGADOS[metrica]
        metrica, p = "personalizada", {**p, "medida": medida, "forma": forma}
    if metrica not in TIPOS:
        raise ValueError(f"métrica desconhecida: {metrica!r} (use {', '.join(TIPOS)})")
    saida: dict = {}
    forma = None
    if metrica == "personalizada":
        medida = str(p.get("medida") or "").strip().lower()
        if medida not in MEDIDAS:
            raise ValueError(f"na Personalizada, a medida deve ser {', '.join(MEDIDAS)} (veio {medida!r})")
        forma = str(p.get("forma") or "total").strip().lower()
        if forma not in COMBINACOES[medida]:
            dica = " (para produtos por cliente, use o tipo mix_medio)" if medida == "produtos" else ""
            raise ValueError(f"{MEDIDAS[medida].lower()} aceita as formas {', '.join(COMBINACOES[medida])}{dica}")
        if medida == "clientes" and forma == "total":
            metrica = "positivacao"
        else:
            saida = {"medida": medida, "forma": forma}
            if forma == "crescimento":
                comparar = str(p.get("comparar") or "periodo_anterior").strip().lower()
                if comparar not in COMPARAR:
                    raise ValueError(f"comparar deve ser {', '.join(COMPARAR)}")
                saida["comparar"] = comparar
    base = str(p.get("clientes") or "todos").strip().lower()
    if base not in BASES:
        raise ValueError(f"base de clientes desconhecida: {base!r} (use {', '.join(BASES)})")
    if base != "todos" and (metrica in ("efetividade", "preco_medio") or forma in ("pct_carteira", "crescimento")):
        raise ValueError(f"{nome_do(metrica, saida)} conta todos os clientes (sem base de clientes)")
    if metrica in ("positivacao", "mix_medio", "frequencia") or forma in ("total", "por_cliente"):
        saida["clientes"] = base
    if metrica == "positivacao":
        meta_em = str(p.get("meta_em") or "clientes").strip().lower()
        if meta_em not in META_EM:
            raise ValueError(f"meta_em deve ser {' ou '.join(META_EM)} (veio {meta_em!r})")
        if meta_em == "pct_base":
            if base != "todos":
                raise ValueError("a positivação em % da base conta todos os clientes (sem base de clientes)")
            saida["meta_em"] = meta_em
    if base == "recuperados":
        try:
            dias = int(p.get("dias_sem_compra") or DIAS_SEM_COMPRA)
        except (TypeError, ValueError):
            raise ValueError("dias_sem_compra deve ser um número inteiro de dias") from None
        if not 1 <= dias <= MAX_DIAS_SEM_COMPRA:
            raise ValueError(f"dias_sem_compra deve ficar entre 1 e {MAX_DIAS_SEM_COMPRA}")
        saida["dias_sem_compra"] = dias
    return metrica, saida


def nome_do(metrica: str, p: dict) -> str:
    if metrica == "positivacao" and p.get("meta_em") == "pct_base":
        return "Positivação em % da base"
    if metrica != "personalizada":
        return TIPOS[metrica]
    medida, forma = p.get("medida"), p.get("forma")
    if forma == "por_cliente":
        return {"faturamento": "Venda média por cliente", "volume": "Volume por cliente"}[medida]
    if forma == "pct_carteira":
        return "Cobertura da carteira"
    if forma == "crescimento":
        return {"faturamento": "Crescimento do faturamento", "volume": "Crescimento do volume",
                "clientes": "Crescimento da positivação"}[medida]
    return {"faturamento": "Faturamento", "volume": "Volume", "produtos": "Mix de produtos"}[medida]


def texto_base(p: dict) -> str:
    base = p.get("clientes", "todos")
    if base == "recuperados":
        return f"clientes recuperados (sem compra há {p.get('dias_sem_compra', DIAS_SEM_COMPRA)} dias ou mais antes do início)"
    return BASES[base]


def descritor(metrica: str, p: dict, unidade: str | None = None) -> dict:
    """O que a página e a IA precisam para mostrar a campanha: nome, como formatar os valores e como ler a meta.
    formato: moeda, quantidade (com a unidade), clientes, produtos, pct (valor em fração) ou razao (com sufixo)."""
    medida, forma = p.get("medida"), p.get("forma")
    d = {"tipo": metrica, "medida": medida, "forma": forma, "nome": nome_do(metrica, p), "comportamento": "soma",
         "formato": "moeda", "sufixo": "", "casas": 0, "unidade": unidade or "", "sentido": 1, "meta_em_pct": False,
         "numerador": None, "denominador": None, "aberturas": ["area", "segmento", "produto"], "abrir_padrao": None,
         "base": p.get("clientes", "todos"), "base_texto": texto_base(p) if p.get("clientes") else "",
         "comparar": p.get("comparar"), "meta_em": None, "cobertura": False}
    if metrica == "positivacao":
        if p.get("meta_em") == "pct_base":
            d.update(formato="pct", casas=1, comportamento="acumula_taxa", meta_em_pct=True, media_mensal=True,
                     descricao="clientes que o vendedor atendeu ÷ os clientes ativos da carteira dele no início da "
                               "campanha (num período de mais de 31 dias, a média dos meses); antes do histórico da "
                               "carteira (15/09/2026), ÷ a META CLIENTE da planilha de metas",
                     rotulo_meta="% da base", numerador="Clientes atendidos",
                     denominador="Clientes ativos no início", aberturas=["area", "segmento"])
        else:
            d.update(formato="clientes", descricao="clientes distintos com venda no período",
                     rotulo_meta="clientes por vendedor")
        d.update(meta_em=p.get("meta_em", "clientes"), cobertura=p.get("clientes", "todos") == "todos")
    elif metrica == "mix_medio":
        d.update(formato="razao", casas=2, sufixo="produtos por cliente", comportamento="taxa",
                 descricao="produtos da campanha levados por cliente positivado (média, como no Power BI)",
                 rotulo_meta="produtos por cliente", numerador="Produtos levados (somando os clientes)",
                 denominador="Clientes positivados", aberturas=["area", "segmento"])
    elif metrica == "efetividade":
        d.update(formato="pct", casas=1, comportamento="taxa", meta_em_pct=True, media_diaria=True,
                 descricao="média da efetividade de cada dia (pedidos na rota do dia ÷ visitas esperadas no dia, pelos "
                           "dias de atendimento das áreas e pela frequência de compra de cada cliente), pela carteira "
                           "do vendedor; pedido de cliente de área de outro dia não conta, e dias sem visita esperada "
                           "ficam fora. Na área com mais de um dia (os dias em que o vendedor pode atender), a semana "
                           "conta como um dia só, no último dia marcado: o cliente tem uma visita, que vale com o "
                           "pedido em qualquer um dos dias",
                 rotulo_meta="% de efetividade", numerador="Pedidos na rota", denominador="Visitas esperadas",
                 aberturas=["area", "segmento"], abrir_padrao="area")
    elif metrica == "frequencia":
        d.update(formato="razao", casas=2, sufixo="semanas por cliente", comportamento="acumula_taxa",
                 descricao="semanas com compra por cliente positivado (média, como no Power BI)",
                 rotulo_meta="semanas com compra por cliente", numerador="Semanas com compra (somando os clientes)",
                 denominador="Clientes positivados", aberturas=["segmento", "area"], abrir_padrao="segmento")
    elif metrica == "preco_medio":
        d.update(formato="pct", casas=1, comportamento="taxa", meta_em_pct=True,
                 descricao="preço médio (venda líquida ÷ quantidade) de cada produto contra o preço-alvo. Na campanha, "
                           "o % da meta é o aumento de preço feito sobre a base de cada vendedor ÷ o aumento até o "
                           "preço-alvo, somados em R$ nas quantidades vendidas agora; no objetivo, o índice compara o "
                           "vendido com o que seria nos preços-alvo (100% = no alvo)",
                 rotulo_meta="o preço-alvo de cada produto", aberturas=[])
    elif forma == "pct_carteira":
        d.update(formato="pct", casas=1, comportamento="taxa", meta_em_pct=True,
                 descricao="clientes ativos da carteira do vendedor que compraram (de qualquer vendedor)",
                 rotulo_meta="% da carteira", numerador="Clientes da carteira que compraram",
                 denominador="Clientes ativos da carteira", aberturas=["area", "segmento"])
    else:
        formato = {"faturamento": "moeda", "volume": "quantidade", "clientes": "clientes", "produtos": "produtos"}[medida]
        d.update(formato=formato)
        if forma == "crescimento":
            d.update(meta_em_pct=True, aberturas=[], rotulo_meta=f"% de crescimento sobre {COMPARAR[p['comparar']]}",
                     descricao=f"{MEDIDAS[medida].lower()} no período, contra {COMPARAR[p['comparar']]}")
        elif forma == "por_cliente":
            d.update(comportamento="taxa", casas=2 if medida == "faturamento" else 1, sufixo="por cliente",
                     numerador=MEDIDAS[medida], denominador="Clientes positivados",
                     descricao=f"{MEDIDAS[medida].lower()} ÷ clientes positivados",
                     rotulo_meta="por cliente")
        else:
            d.update(descricao={"faturamento": "venda líquida (descontando as devoluções), em R$, como nas metas",
                                "volume": "quantidade vendida, na unidade dos produtos (descontando as devoluções)",
                                "produtos": "produtos distintos vendidos no período"}[medida],
                     rotulo_meta={"faturamento": "R$ por vendedor", "volume": "quantidade por vendedor",
                                  "produtos": "produtos por vendedor"}[medida])
    if d["base_texto"] and d["base"] != "todos":
        d["descricao"] += f"; conta {d['base_texto']}"
    return d


def filtros_aceitos(metrica: str, p: dict) -> tuple[str, ...]:
    if metrica in ("efetividade", "preco_medio"):
        return FILTROS_CLIENTE
    return tuple(FILTROS)


def periodo_base(inicio: dt.date, fim: dt.date, comparar: str) -> tuple[dt.date, dt.date]:
    """Período de comparação do crescimento. Período anterior: campanha de meses cheios compara com os mesmos meses
    logo antes; senão, com o mesmo número de dias logo antes do início."""
    if comparar == "ano_anterior":
        def antes(d):
            try:
                return d.replace(year=d.year - 1)
            except ValueError:  # 29 de fevereiro
                return d.replace(year=d.year - 1, day=28)
        return antes(inicio), antes(fim)
    if inicio.day == 1 and (fim + dt.timedelta(days=1)).day == 1:
        meses = (fim.year - inicio.year) * 12 + fim.month - inicio.month + 1
        n = inicio.year * 12 + inicio.month - 1 - meses
        return dt.date(n // 12, n % 12 + 1, 1), inicio - dt.timedelta(days=1)
    dias = (fim - inicio).days + 1
    return inicio - dt.timedelta(days=dias), inicio - dt.timedelta(days=1)


def janela_base(inicio: dt.date, fim: dt.date) -> tuple[dt.date, dt.date]:
    """Janela da base das campanhas de antes da 012 (base_periodo vazio): o mesmo número de dias, logo antes do
    início."""
    dias = (fim - inicio).days + 1
    return inicio - dt.timedelta(days=dias), inicio - dt.timedelta(days=1)


def janela_fechada(inicio: dt.date, periodo: str) -> tuple[dt.date, dt.date]:
    """Janela da base de uma campanha (página Gestão): o último período fechado que termina antes do início. Semana
    de segunda a domingo; quinzena de 1 a 15 ou de 16 ao fim do mês; trimestre e semestre do ano civil."""
    if periodo not in PERIODOS_BASE:
        raise ValueError(f"período da base desconhecido: {periodo!r} (use {', '.join(PERIODOS_BASE)})")
    ontem = inicio - dt.timedelta(days=1)
    if periodo == "semana":
        fim = ontem - dt.timedelta(days=ontem.isoweekday() % 7)  # o último domingo antes do início
        return fim - dt.timedelta(days=6), fim
    if periodo == "quinzena":
        if inicio.day > 15:
            return inicio.replace(day=1), inicio.replace(day=15)
        fim = inicio.replace(day=1) - dt.timedelta(days=1)
        return fim.replace(day=16), fim
    meses = {"mes": 1, "trimestre": 3, "semestre": 6, "ano": 12}[periodo]
    n = inicio.year * 12 + (inicio.month - 1) // meses * meses - meses  # o primeiro mês do período anterior
    de = dt.date(n // 12, n % 12 + 1, 1)
    return de, dt.date(inicio.year, (inicio.month - 1) // meses * meses + 1, 1) - dt.timedelta(days=1)


def unidades(cur, filtros: dict, data_ref: dt.date) -> list[str]:
    """Unidades dos produtos que os filtros pegam (os escolhidos e os vendidos nos últimos 12 meses)."""
    onde, params = _onde(filtros, FILTROS_PRODUTO, "p.")
    escolhidos = filtros.get("produtos") or [-1]
    onde.append(f"(p.id_produto IN ({_marcas(escolhidos)}) OR p.id_produto IN "
                f"(SELECT DISTINCT id_produto FROM _vendas WHERE data > ?))")
    params += [*escolhidos, data_ref - dt.timedelta(days=365)]
    sql = (f"SELECT DISTINCT upper(trim(COALESCE(p.unidade, ''))) FROM produtos p "
           f"WHERE p.grupo <> 'fora' AND {' AND '.join(onde)} ORDER BY 1")
    return [u for (u,) in cur.execute(sql, params).fetchall()]


# --- situação ---------------------------------------------------------------------------------
def calendario_periodo(cal, inicio: dt.date, fim: dt.date, regiao: str, data_ref: dt.date) -> dict:
    """Dias úteis da campanha na região, quantos já passaram até data_ref e o ritmo esperado (como
    Calendario.resumo, mas no período da campanha)."""
    total = decorridos = 0.0
    d = inicio
    while d <= fim:
        peso = cal.dia(d, regiao)["peso"]
        total += peso
        if d <= data_ref:
            decorridos += peso
        d += dt.timedelta(days=1)
    situacao = "fechado" if data_ref >= fim else ("futuro" if data_ref < inicio else "aberto")
    ritmo = decorridos / total if total else (1.0 if situacao == "fechado" else 0.0)
    return {"regiao": regiao, "dias_uteis": total, "dias_decorridos": decorridos, "dias_restantes": total - decorridos,
            "ritmo": ritmo, "situacao": situacao}


def bloco_taxa(valor, meta, situacao: str, sentido: int = 1) -> dict:
    """Média ou percentual contra a meta, sem ritmo nem projeção. sentido -1: menor é melhor."""
    if not meta:
        st = "sem_meta"
    elif valor is None:
        st = "no_ritmo" if situacao == "futuro" else "sem_dados"
    else:
        # com a precisão que a página mostra (0,1%): "100,0%" não fica em atenção por 99,997%
        alcance = round(valor / meta if sentido > 0 else (meta / valor if valor else float("inf")), 3)
        if situacao == "futuro":
            st = "no_ritmo"
        elif alcance >= 1:
            st = "batida" if situacao == "fechado" else "no_ritmo"
        else:
            st = "atencao" if alcance >= 0.9 else "abaixo"
    return {"meta": meta, "realizado": valor, "pct": _div(valor, meta) if valor is not None else None, "status": st,
            "projecao": None, "projecao_pct": None, "falta": None, "falta_por_dia": None, "esperado": None}


def bloco(comportamento: str, valor, meta, cal: dict, sentido: int = 1) -> dict:
    if comportamento == "soma":
        return bloco_soma(valor or 0.0, meta, cal)
    if valor is None or comportamento == "taxa":
        return bloco_taxa(valor, meta, cal["situacao"], sentido)
    b = bloco_soma(valor, meta, cal)  # acumula_taxa: o ritmo vale, a projeção linear não
    return {**b, "projecao": None, "projecao_pct": None, "falta": None, "falta_por_dia": None}


# --- medição ----------------------------------------------------------------------------------
_VENDA = "tipo = 'venda'"
_CLIENTE = "tipo_cliente = 'CLIENTE'"
_POSITIVADOS = f"COUNT(DISTINCT id_cliente) FILTER (WHERE {_VENDA})"
_SEMANA = "(day(data) - 1 + dayofweek(date_trunc('month', data))) // 7"  # dayofweek: domingo = 0


def _base(c: dict, inicio: dt.date) -> tuple[list[str], list]:
    """Trecho do WHERE (sobre a view faturamento) com a base de clientes da campanha."""
    p = c["parametros"]
    base = p.get("clientes", "todos")
    if base == "todos":
        return [], []
    if base == "novos":
        return [_CLIENTE, "id_cliente NOT IN (SELECT id_cliente FROM _vendas WHERE tipo_cliente = 'CLIENTE' "
                          "AND id_cliente IS NOT NULL AND data < ?)"], [inicio]
    if base == "recuperados":
        limite = inicio - dt.timedelta(days=p.get("dias_sem_compra", DIAS_SEM_COMPRA))
        return [_CLIENTE, "id_cliente IN (SELECT id_cliente FROM _vendas WHERE tipo_cliente = 'CLIENTE' AND data < ? "
                          "GROUP BY 1 HAVING MAX(data) <= ?)"], [inicio, limite]
    onde, params = _onde(c["filtros"], FILTROS_PRODUTO, "p.")
    sub = ("SELECT v.id_cliente FROM _vendas v JOIN produtos p USING (id_produto) WHERE v.tipo_cliente = 'CLIENTE' "
           "AND v.id_cliente IS NOT NULL AND v.data < ?" + "".join(f" AND {o}" for o in onde))
    return [_CLIENTE, f"id_cliente {'NOT IN' if base == 'nunca_compraram' else 'IN'} ({sub})"], [inicio, *params]


def _expressoes(c: dict) -> tuple[str, str | None, list, list[str], list]:
    """(numerador, denominador, parâmetros do SELECT, WHERE extra, parâmetros do WHERE extra) na view faturamento."""
    metrica, p, filtros = c["metrica"], c["parametros"], c["filtros"]
    if metrica == "positivacao":
        return f"COUNT(DISTINCT id_cliente) FILTER (WHERE {_VENDA} AND {_CLIENTE})", None, [], *_onde(filtros)
    if metrica == "mix_medio":  # os filtros de produto só no numerador: o denominador são todos os positivados
        onde_p, params_p = _onde(filtros, FILTROS_PRODUTO)
        filtro = "".join(f" AND {o}" for o in onde_p)
        onde_c, params_c = _onde(filtros, FILTROS_CLIENTE)
        return (f"COUNT(DISTINCT (id_cliente, id_produto)) FILTER (WHERE {_VENDA}{filtro})", _POSITIVADOS, params_p,
                [_CLIENTE, *onde_c], params_c)
    if metrica == "frequencia":
        onde, params = _onde(filtros)
        return (f"COUNT(DISTINCT (id_cliente, year(data), month(data), {_SEMANA})) FILTER (WHERE {_VENDA})",
                _POSITIVADOS, [], [_CLIENTE, *onde], params)
    medida, forma = p["medida"], p["forma"]
    soma = {"faturamento": "SUM(valor_liquido)", "volume": "SUM(quantidade)",
            "clientes": f"COUNT(DISTINCT id_cliente) FILTER (WHERE {_VENDA} AND {_CLIENTE})",
            "produtos": f"COUNT(DISTINCT id_produto) FILTER (WHERE {_VENDA})"}[medida]
    onde, params = _onde(filtros)
    if forma == "por_cliente":
        return soma, _POSITIVADOS, [], [_CLIENTE, *onde], params
    return soma, None, [], onde, params


def _numero(x) -> float:
    return float(x or 0)


def _fat(cur, c: dict, ids: list[int], inicio: dt.date, ate: dt.date, abrir: str | None = None) -> dict:
    """Os indicadores da view faturamento: por vendedor e o total (sem repetir clientes), e a abertura."""
    num, den, params_sel, onde_extra, params_extra = _expressoes(c)
    onde_b, params_b = _base(c, inicio)
    onde = ["data BETWEEN ? AND ?", f"id_vendedor IN ({_marcas(ids)})", *onde_extra, *onde_b]
    params = [inicio, ate, *ids, *params_extra, *params_b]
    where = " AND ".join(onde)
    den_sql = den or "NULL"
    linhas = cur.execute(f"SELECT GROUPING(id_vendedor), id_vendedor, {num}, {den_sql} FROM faturamento WHERE {where} "
                         f"GROUP BY GROUPING SETS ((id_vendedor), ())", [*params_sel, *params]).fetchall()
    r = {"vend": {}, "total": {"num": 0.0, "den": 0.0 if den else None}}
    for g, vid, n, d in linhas:
        valor = {"num": _numero(n), "den": _numero(d) if den else None}
        if g:
            r["total"] = valor
        else:
            r["vend"][vid] = valor
    if abrir:
        chave, nome = {"area": ("COALESCE(area, '(sem área)')",) * 2, "segmento": ("COALESCE(segmento, '(sem segmento)')",) * 2,
                       "produto": ("id_produto", "any_value(produto)")}[abrir]
        r["abertura"] = [{"chave": k, "nome": nm, "num": _numero(n), "den": _numero(d) if den else None}
                         for k, nm, n, d in cur.execute(
                             f"SELECT {chave}, {nome}, {num}, {den_sql} FROM faturamento WHERE {where} GROUP BY ALL",
                             [*params_sel, *params]).fetchall()]
    return r


def _carteira(c: dict, ids: list[int]) -> tuple[str, list]:
    onde, params = _onde(c["filtros"], FILTROS_CLIENTE, "k.")
    return " AND ".join([f"k.id_vendedor_carteira IN ({_marcas(ids)})", *onde]), [*ids, *params]


def _pct_carteira(cur, c: dict, ids: list[int], inicio: dt.date, ate: dt.date, abrir: str | None = None) -> dict:
    """Clientes ativos da carteira que compraram (de qualquer vendedor) ÷ clientes ativos da carteira."""
    onde_p, params_p = _onde(c["filtros"], FILTROS_PRODUTO)
    onde_k, params_k = _carteira(c, ids)
    comprou = (f"SELECT DISTINCT id_cliente FROM faturamento WHERE {_VENDA} AND {_CLIENTE} AND data BETWEEN ? AND ?"
               + "".join(f" AND {o}" for o in onde_p))
    params = [inicio, ate, *params_p, *params_k]
    base = (f"FROM clientes k LEFT JOIN ({comprou}) f ON f.id_cliente = k.id_cliente "
            f"WHERE NOT COALESCE(k.inativo, false) AND {onde_k}")
    r = {"vend": {}, "total": {"num": 0.0, "den": 0.0}}
    for g, vid, n, d in cur.execute(f"SELECT GROUPING(k.id_vendedor_carteira), k.id_vendedor_carteira, "
                                    f"COUNT(f.id_cliente), COUNT(*) {base} "
                                    f"GROUP BY GROUPING SETS ((k.id_vendedor_carteira), ())", params).fetchall():
        valor = {"num": _numero(n), "den": _numero(d)}
        if g:
            r["total"] = valor
        else:
            r["vend"][vid] = valor
    if abrir in ("area", "segmento"):
        col = f"COALESCE(k.{abrir}, '(sem {'área' if abrir == 'area' else 'segmento'})')"
        r["abertura"] = [{"chave": k, "nome": k, "num": _numero(n), "den": _numero(d)} for k, n, d in cur.execute(
            f"SELECT {col}, COUNT(f.id_cliente), COUNT(*) {base} GROUP BY 1", params).fetchall()]
    return r


def meses_cobertura(inicio: dt.date, fim: dt.date, ate: dt.date,
                    por_mes: bool = False) -> list[tuple[dt.date, dt.date, dt.date]]:
    """As partes da cobertura: (o dia da lista de ativos, de, até). Período de até 31 dias (de inicio a fim): uma parte
    só, com a lista do primeiro dia; acima disso, uma por mês do calendário, com os dias do período que caem nele, e a
    média dos % dos meses. A lista é a do início do período em todas as partes (a campanha: decisão do usuário,
    2026-10-23) ou, com por_mes (a base de trimestre, semestre ou ano), a do primeiro dia de cada parte. ate: até onde
    os dados vão (o período em andamento)."""
    ate = min(ate, fim)
    if ate < inicio:
        return []
    if (fim - inicio).days + 1 <= MAX_DIAS_UM_MES:
        return [(inicio, inicio, ate)]
    partes, d = [], inicio
    while d <= ate:
        proximo = (d.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        partes.append((d if por_mes else inicio, d, min(proximo - dt.timedelta(days=1), ate)))
        d = proximo
    return partes


def _fonte(dia: dt.date, inicio_hist: dt.date | None) -> str:
    """De onde vem a lista de ativos de um dia: o histórico da carteira (que já existia nesse dia), a planilha de metas
    (antes dele) ou pendente (o cache ainda sem o histórico, num dia desde HISTORICO_DESDE)."""
    if inicio_hist and inicio_hist <= dia:
        return "historico"
    return "pendente" if inicio_hist is None and dia >= HISTORICO_DESDE else "planilha"


def _cobertura(cur, c: dict, ids: list[int], inicio: dt.date, ate: dt.date, abrir: str | None = None) -> dict:
    """A cobertura da positivação (decisões do usuário, 2026-10-23): os clientes que o vendedor atendeu ÷ os clientes
    ativos da carteira dele no início (a lista não muda: quem entra ou volta depois do início não conta nos ativos, e
    quem sai continua). O numerador são todos os que ele atendeu, da lista ou não, e o % pode passar de 100%. Num
    período de mais de 31 dias, a média dos meses (meses_cobertura; na base, c["lista_por_mes"], cada mês com a sua
    lista). A lista vem:
    - do histórico da carteira (bi/carteira.py), desde o primeiro dia conferido: os clientes com um trecho no dia, sem
      "PEDIDO BLOQUEADO", na carteira do vendedor naquele dia. Os filtros de cliente (UF, segmento, área) valem pelo
      trecho nos ativos e pelo cadastro nos atendidos;
    - antes dele, da META CLIENTE do vendedor na planilha de metas no mês do dia, que acompanha os ativos da carteira
      no começo do mês (o "% Meta Clientes Realizada" do Power BI). Sem saber quais são os clientes, o filtro de
      cliente deixa a parte sem número.
    Os filtros de produto valem nos dois (só no numerador). Vendedor sem número numa parte (fora da planilha, sem
    ativos) fica sem cobertura no período; sem o histórico no cache, as listas desde HISTORICO_DESDE ficam pendentes.
    Devolve, por vendedor e no total, {atendidos, ativos, pct, meses: [{mes, fonte, atendidos, ativos, pct}], falta,
    pendente, lista (o dia da lista, se é um só)}, os avisos e, com abrir (área ou segmento, só com todas as partes do
    histórico), a abertura."""
    filtros = c["filtros"]
    partes = meses_cobertura(inicio, max(c.get("fim") or ate, inicio), ate, bool(c.get("lista_por_mes")))
    inicio_hist = cur.execute("SELECT min(data) FROM carteira_retratos").fetchone()[0]
    onde_p, params_p = _onde(filtros, FILTROS_PRODUTO)
    onde_c, params_c = _onde(filtros, FILTROS_CLIENTE)
    onde_t, _ = _onde(filtros, FILTROS_CLIENTE, "t.")
    sem = f"'(sem {'área' if abrir == 'area' else 'segmento'})'"

    def atendidos(de, a, vendedores, grupo, cliente):
        """{grupo: clientes distintos que cada vendedor atendeu entre de e a}, somados entre os vendedores."""
        onde = onde_p + (onde_c if cliente else [])
        sql = (f"SELECT g, COUNT(*) FROM (SELECT DISTINCT id_vendedor, id_cliente, {grupo} AS g FROM faturamento "
               f"WHERE {_VENDA} AND {_CLIENTE} AND data BETWEEN ? AND ? AND id_vendedor IN ({_marcas(vendedores)})"
               + "".join(f" AND {o}" for o in onde) + ") GROUP BY 1")
        params = [de, a, *vendedores, *params_p, *(params_c if cliente else [])]
        return {k: _numero(n) for k, n in cur.execute(sql, params).fetchall()}

    def lista(dia, grupo):
        """{grupo: clientes ativos da carteira no dia}, pelo trecho de cada cliente que cobre o dia."""
        sql = ("WITH t AS (SELECT * FROM clientes_vigencias WHERE de <= ? AND (ate IS NULL OR ate >= ?) "
               "QUALIFY row_number() OVER (PARTITION BY id_cliente ORDER BY de DESC) = 1) "
               f"SELECT {grupo}, COUNT(*) FROM t WHERE NOT t.bloqueado AND t.id_vendedor IN ({_marcas(ids)})"
               + "".join(f" AND {o}" for o in onde_t) + " GROUP BY 1")
        return {k: _numero(n) for k, n in cur.execute(sql, [dia, dia, *ids, *params_c]).fetchall()}

    vend = {v: {"meses": [], "falta": [], "pendente": False} for v in ids}
    total = {"meses": [], "falta": [], "pendente": False}
    avisos, abertura, sem_planilha, com_filtro = [], {}, set(), []
    for dia, de, a in partes:
        fonte = _fonte(dia, inicio_hist)
        chave = de.isoformat()[:7]
        if fonte == "pendente":
            for x in (*vend.values(), total):
                x["pendente"] = True
            continue
        por_v: dict[int, tuple[float, float]] = {}
        if fonte == "planilha":
            if onde_c:
                com_filtro.append(f"{dia:%m/%Y}")
            else:
                metas = dict(cur.execute(f"SELECT id_vendedor, meta_clientes FROM metas_vendedor WHERE ano = ? AND mes = ? "
                                         f"AND id_vendedor IN ({_marcas(ids)})", [dia.year, dia.month, *ids]).fetchall())
                feitos = atendidos(de, a, ids, "id_vendedor", False)
                por_v = {v: (feitos.get(v, 0.0), _numero(metas[v])) for v in ids if metas.get(v)}
                sem_planilha |= {v for v in ids if not metas.get(v)}
        else:
            ativos = lista(dia, "t.id_vendedor")
            feitos = atendidos(de, a, ids, "id_vendedor", True)
            por_v = {v: (feitos.get(v, 0.0), d) for v, d in ativos.items()}
            com_lista = [v for v in ids if ativos.get(v)]  # como no total: só os vendedores com o número
            if abrir in ("area", "segmento") and com_lista:
                ds = lista(dia, f"COALESCE(t.{abrir}, {sem})")
                ns = atendidos(de, a, com_lista, f"COALESCE({abrir}, {sem})", True)
                for k in ds.keys() | ns.keys():
                    abertura.setdefault(k, []).append((ns.get(k, 0.0), ds.get(k, 0.0)))
        soma_n = soma_d = 0.0
        for v in ids:
            n, d = por_v.get(v, (0.0, 0.0))
            if d:
                vend[v]["meses"].append({"mes": chave, "fonte": fonte, "atendidos": n, "ativos": d, "pct": n / d})
                soma_n, soma_d = soma_n + n, soma_d + d
            else:
                vend[v]["falta"].append(chave)
        if soma_d:
            total["meses"].append({"mes": chave, "fonte": fonte, "atendidos": soma_n, "ativos": soma_d,
                                   "pct": soma_n / soma_d})
        else:
            total["falta"].append(chave)
    dias = {dia for dia, _, _ in partes}
    um_dia = next(iter(dias)).isoformat() if len(dias) == 1 else None

    def fechar(x: dict) -> dict:
        meses = x["meses"]
        completo = bool(meses) and not x["pendente"] and not x["falta"]
        return {"atendidos": sum(m["atendidos"] for m in meses), "ativos": sum(m["ativos"] for m in meses),
                "pct": sum(m["pct"] for m in meses) / len(meses) if completo else None, "meses": meses,
                "falta": x["falta"], "pendente": x["pendente"], "lista": um_dia}

    if total["pendente"]:
        avisos.append("o histórico da carteira ainda não chegou do computador da empresa; a cobertura (% da base) "
                      "aparece depois da próxima atualização")
    if com_filtro:
        avisos.append("com filtro de cliente (UF, segmento ou área), a cobertura só sai com o histórico da carteira "
                      f"(desde 15/09/2026): {', '.join(com_filtro)} fica{'m' if len(com_filtro) > 1 else ''} sem o % "
                      "da base")
    if sem_planilha:
        n = len(sem_planilha)
        avisos.append(f"{n} vendedor{'es' if n != 1 else ''} sem a META CLIENTE na planilha de metas em algum mês "
                      f"fica{'m' if n != 1 else ''} sem a cobertura (% da base)")
    r = {"vend": {v: fechar(x) for v, x in vend.items()}, "total": fechar(total), "avisos": avisos}
    if abrir in ("area", "segmento") and partes and all(_fonte(dia, inicio_hist) == "historico" for dia, _, _ in partes):
        r["abertura"] = [{"chave": k, "nome": k, "num": sum(n for n, _ in xs), "den": sum(d for _, d in xs),
                          "valor": (sum(n / d for n, d in xs) / len(xs)
                                    if len(xs) == len(partes) and all(d for _, d in xs) else None)}
                         for k, xs in abertura.items()]
    return r


def _como_valor(x: dict) -> dict:
    """A cobertura como valor do indicador (na positivação em % da base): numerador, denominador e a média dos meses."""
    return {"num": x["atendidos"], "den": x["ativos"], "valor": x["pct"], "meses": len(x["meses"]),
            "pendente": x["pendente"]}


def da_base(x: dict | None) -> dict | None:
    """A cobertura de um vendedor (ou do total) como a página e a IA recebem: os meses em número, as fontes, os meses
    sem número (MM/AAAA) e o dia da lista de ativos (None: na base longa, o primeiro dia de cada mês)."""
    if not x:
        return None
    return {"atendidos": _redondo(x["atendidos"]), "ativos": _redondo(x["ativos"]), "pct": _redondo(x["pct"]),
            "meses": len(x["meses"]), "fontes": sorted({m["fonte"] for m in x["meses"]}),
            "falta": [f"{m[5:]}/{m[:4]}" for m in x["falta"]], "pendente": x["pendente"], "lista": x.get("lista")}


def _media_dos_dias(pedidos: Counter, visitas: Counter) -> dict:
    """A efetividade de cada dia com visita esperada (pedidos na rota do dia ÷ visitas do dia) e a média desses dias;
    num e den somam só esses dias (o que a página mostra ao lado)."""
    dias = sorted(d for d, n in visitas.items() if n)
    return {"num": float(sum(pedidos[d] for d in dias)), "den": float(sum(visitas[d] for d in dias)),
            "valor": sum(pedidos[d] / visitas[d] for d in dias) / len(dias) if dias else None, "dias": len(dias)}


_PEDIDO_VALIDO = "p.tipo_cliente = 'CLIENTE' AND p.cancelada = 0 AND p.tipopedido = 'PEDIDOVENDA'"
_VISITAVEL = "NOT COALESCE(k.inativo, false) AND NOT contains(upper(COALESCE(k.cliente, '')), 'PEDIDO BLOQUEADO')"


def _efetividade(cur, c: dict, ids: list[int], inicio: dt.date, ate: dt.date, areas: dict[int, list[int]],
                 abrir: str | None = None, distintos: bool = False, atendido_no_dia: bool = False,
                 por_cliente: bool = False) -> dict:
    """A média da efetividade de cada dia, pelo vendedor da carteira: em cada dia com visita esperada, os pedidos na
    rota do dia (de clientes das áreas atendidas nesse dia da semana) ÷ as visitas esperadas no dia. Pedido de cliente
    de área de outro dia não conta (o "fora de rota" do Power BI). Dia sem visita esperada (o fim de semana, o dia sem
    área) fica fora da média. Cliente em área sem linha em areas_atendimento (pendente) fica fora e entra no aviso;
    área com dias vazios (não atendida) fica fora sem aviso.

    Uma visita por cliente em cada semana (de domingo a sábado) com dia marcado na área dele. Os dias marcados são os
    dias em que o vendedor PODE atender, e a semana conta como um dia só (decisão do usuário, 11/11/2026): a visita
    é atendida se o cliente fez pedido em qualquer um deles (contam os pedidos do primeiro; os dos outros dias da
    semana, não) e entra, com ou sem pedido, no último dia marcado da semana. Assim a semana entra inteira no período
    em que ela termina, com os pedidos dos dias de antes do início. Na área de um dia só, é a conta de sempre: a
    visita e os pedidos caem nesse dia.

    atendido_no_dia (os atendimentos do painel de desempenho, que olham um dia): a visita atendida conta no dia do
    pedido, e só a sem pedido fica no último dia marcado; o período só escolhe os dias (o atendido antes do início
    fica fora, e a semana que termina depois do fim entra com os atendidos até ele).

    Esperado pela frequência de compra do cliente (frequencia_semanas, da rede do cadastro): o semanal, toda semana; o
    quinzenal, se não comprou nos 7 dias antes do primeiro dia marcado da semana; o mensal, se não comprou nos 21 dias
    antes (as três semanas anteriores). O cliente fora da previsão que faz pedido num dia marcado também conta a visita
    (decisão do usuário: antes o pedido contava sem a visita, e o dia passava de 100%). Compra = pedido de venda (de
    qualquer vendedor e em qualquer dia). Cliente sem frequência no cadastro conta como semanal. O pedido de cliente
    inativo ou com "PEDIDO BLOQUEADO" no nome conta sem visita, como antes.

    distintos: o numerador conta os clientes com pedido na rota do dia (cada um uma vez), não os pedidos: os
    atendimentos do painel de desempenho (bi/desempenho.py). As visitas esperadas são as mesmas.

    por_cliente: devolve também, em "clientes", as linhas de cada cliente que entram na conta (a lista de clientes do
    painel de desempenho): {"id", "vendedor", "id_area", "area", "dia", "pedidos", "visitas"}. Saem das mesmas linhas
    que a conta soma, então batem com ela."""
    onde_k, params_k = _carteira(c, ids)
    grupos = ("k.id_vendedor_carteira AS v, k.id_area AS a, COALESCE(k.area, '(sem área)') AS ar, "
              "COALESCE(k.segmento, '(sem segmento)') AS s")
    rota = sorted((a, d) for a, dias in areas.items() for d in dias)
    sem_dia, sem_frequencia = cur.execute(
        f"SELECT COUNT(*) FILTER (WHERE k.id_area IS NULL OR k.id_area NOT IN (SELECT unnest(?::INTEGER[]))), "
        f"COUNT(*) FILTER (WHERE k.id_area IN (SELECT unnest(?::INTEGER[])) AND k.frequencia_semanas IS NULL) "
        f"FROM clientes k WHERE {onde_k} AND {_VISITAVEL}",
        [sorted(areas), sorted(a for a, d in areas.items() if d), *params_k]).fetchone()
    pedidos: dict = {}  # na rota: o dia do pedido é um dia de atendimento da área do cliente
    visitas: dict = {}
    clientes: list[dict] = []
    if rota:
        # As semanas inteiras que tocam o período: o primeiro e o último dia marcado delas podem cair fora dele.
        de = inicio - dt.timedelta(days=inicio.isoweekday() % 7)  # o domingo
        ate_sabado = ate + dt.timedelta(days=6 - ate.isoweekday() % 7)
        dias = [de + dt.timedelta(days=i) for i in range((ate_sabado - de).days + 1)]
        consulta = (
                f"WITH rota AS (SELECT unnest(?::INTEGER[]) AS id_area, unnest(?::INTEGER[]) AS dia_semana), "
                f"dias AS (SELECT unnest(?::DATE[]) AS dia), "
                f"compras AS (SELECT p.id_cliente, p.data, {'1' if distintos else 'SUM(p.pedidos)'} AS n "
                f"FROM _pedidos_venda p WHERE {_PEDIDO_VALIDO} AND p.data BETWEEN ? AND ? GROUP BY 1, 2), "
                # os dias marcados da área de cada cliente, com a semana (o domingo)
                f"agenda AS (SELECT k.id_cliente, {grupos}, x.dia, "
                f"x.dia - CAST(isodow(x.dia) % 7 AS INTEGER) AS semana, "
                f"COALESCE(k.frequencia_semanas, 1) AS semanas, {_VISITAVEL} AS visitavel "
                f"FROM clientes k JOIN rota r ON r.id_area = k.id_area JOIN dias x ON isodow(x.dia) = r.dia_semana "
                f"WHERE {onde_k}), "
                # cada cliente em cada semana: o primeiro e o último dia marcado e o primeiro com pedido
                f"semanas AS (SELECT g.id_cliente, g.v, g.a, g.ar, g.s, g.semana, any_value(g.semanas) AS semanas, "
                f"bool_or(g.visitavel) AS visitavel, MIN(g.dia) AS primeiro, MAX(g.dia) AS ultimo, "
                f"MIN(g.dia) FILTER (WHERE c.id_cliente IS NOT NULL) AS atendido "
                f"FROM agenda g LEFT JOIN compras c ON c.id_cliente = g.id_cliente AND c.data = g.dia "
                f"GROUP BY 1, 2, 3, 4, 5, 6), "
                f"marcas AS (SELECT w.id_cliente, w.v, w.a, w.ar, w.s, "
                f"{'w.atendido' if atendido_no_dia else 'w.ultimo'} AS dia, c.n AS pedidos, "
                f"CASE WHEN w.visitavel THEN 1 ELSE 0 END AS visitas "
                f"FROM semanas w JOIN compras c ON c.id_cliente = w.id_cliente AND c.data = w.atendido "
                f"UNION ALL "
                f"SELECT w.id_cliente, w.v, w.a, w.ar, w.s, w.ultimo, 0, 1 FROM semanas w "
                f"WHERE w.atendido IS NULL AND w.visitavel AND (w.semanas <= 1 OR NOT EXISTS ("
                f"SELECT 1 FROM compras p WHERE p.id_cliente = w.id_cliente "
                f"AND p.data BETWEEN w.primeiro - 7 * (w.semanas - 1) AND w.primeiro - 1))) ")
        params = [[a for a, _ in rota], [d for _, d in rota], dias, de - dt.timedelta(days=7 * (MAX_SEMANAS - 1)),
                  ate, *params_k, inicio, ate]
        for v, a, ar, s, data, n_pedidos, n_visitas in cur.execute(
                consulta + "SELECT v, a, ar, s, dia, SUM(pedidos), SUM(visitas) FROM marcas WHERE dia BETWEEN ? AND ? "
                           "GROUP BY 1, 2, 3, 4, 5", params).fetchall():
            if n_pedidos:
                pedidos.setdefault((v, a, ar, s), Counter())[data] += _numero(n_pedidos)
            if n_visitas:
                visitas.setdefault((v, a, ar, s), Counter())[data] += int(n_visitas)
        if por_cliente:
            clientes = [{"id": int(i), "vendedor": int(v), "id_area": a, "area": ar, "dia": data,
                         "pedidos": _numero(n_pedidos), "visitas": int(n_visitas)}
                        for i, v, a, ar, data, n_pedidos, n_visitas in cur.execute(
                            consulta + "SELECT id_cliente, v, a, ar, dia, pedidos, visitas FROM marcas "
                                       "WHERE dia BETWEEN ? AND ? ORDER BY 1, 5", params).fetchall()]
    vend: dict = {}
    total = (Counter(), Counter())  # (pedidos, visitas) por dia
    por: dict = {}
    for chave in {*pedidos, *visitas}:
        v, _, area, seg = chave
        alvos = [vend.setdefault(v, (Counter(), Counter())), total]
        if abrir:
            alvos.append(por.setdefault(area if abrir == "area" else seg, (Counter(), Counter())))
        for p_dia, v_dia in alvos:
            p_dia.update(pedidos.get(chave, {}))
            v_dia.update(visitas.get(chave, {}))
    r = {"vend": {v: _media_dos_dias(*x) for v, x in vend.items()}, "total": _media_dos_dias(*total), "avisos": []}
    if por_cliente:
        r["clientes"] = clientes
    if sem_dia:
        r["avisos"].append(f"{sem_dia} cliente{'s' if sem_dia != 1 else ''} ativo{'s' if sem_dia != 1 else ''} da "
                           f"carteira {SEM_DIA}")
    if sem_frequencia:
        um = sem_frequencia == 1
        r["avisos"].append(f"{sem_frequencia} cliente{'' if um else 's'} ativo{'' if um else 's'} da carteira sem "
                           f"frequência de compra no cadastro (REDE) conta{'' if um else 'm'} como semana"
                           f"{'l' if um else 'is'}")
    if abrir in ("area", "segmento"):
        r["abertura"] = [{"chave": k, "nome": k, **_media_dos_dias(*x)} for k, x in por.items()]
    return r


def _precos(cur, c: dict, ids: list[int], inicio: dt.date, ate: dt.date) -> dict:
    """Preço médio de cada produto por vendedor e no total, e o índice: vendido ÷ quantidades nos preços-alvo."""
    alvo = {m["id"]: m["meta"] for m in c["metas_produto"]}
    prods = sorted(alvo)
    onde_c, params_c = _onde(c["filtros"], FILTROS_CLIENTE)
    onde = ["data BETWEEN ? AND ?", f"id_vendedor IN ({_marcas(ids)})", f"id_produto IN ({_marcas(prods)})", *onde_c]
    linhas = cur.execute(
        f"SELECT GROUPING(id_vendedor), id_vendedor, id_produto, SUM(valor_liquido), SUM(quantidade) FROM faturamento "
        f"WHERE {' AND '.join(onde)} GROUP BY GROUPING SETS ((id_vendedor, id_produto), (id_produto))",
        [inicio, ate, *ids, *prods, *params_c]).fetchall()
    info = {p: (n, (u or "").strip().upper()) for p, n, u in cur.execute(
        f"SELECT id_produto, produto, unidade FROM produtos WHERE id_produto IN ({_marcas(prods)})", prods).fetchall()}

    def item(pid, valor, qtd):  # sem o preço-alvo (a prévia da base, antes de digitar), só o preço
        preco = valor / qtd if qtd > 0 else None
        return {"id": pid, "nome": info.get(pid, (f"Produto {pid}", ""))[0], "unidade": info.get(pid, ("", ""))[1],
                "meta": alvo[pid], "valor": _redondo(valor), "quantidade": _redondo(qtd),
                "preco": _redondo(preco) if preco is not None else None,
                "pct": preco / alvo[pid] if preco is not None and alvo[pid] else None}

    por_vend: dict = {}
    total: dict = {}
    for g, vid, pid, valor, qtd in linhas:
        (total if g else por_vend.setdefault(vid, {}))[pid] = item(pid, _numero(valor), _numero(qtd))

    def indice(itens: dict) -> dict:
        com = [i for i in itens.values() if i["preco"] is not None]
        return {"num": sum(i["valor"] for i in com), "den": sum(i["quantidade"] * i["meta"] for i in com if i["meta"]),
                "produtos": [itens.get(p) or item(p, 0.0, 0.0) for p in prods]}

    return {"vend": {v: indice(por_vend.get(v, {})) for v in ids}, "total": indice(total)}


def alvos_do_vendedor(alvos: dict, proprios: dict | None) -> dict:
    """Os preços-alvo de um vendedor no preço médio: os da campanha ({produto: R$}) e, por cima, a meta própria dele
    (proprios: {"<produto>": R$}, campanha_vendedores.alvos_precos; só valem os produtos da campanha)."""
    proprios = proprios or {}
    return {pid: float(proprios[str(pid)]) if proprios.get(str(pid)) is not None else alvo for pid, alvo in alvos.items()}


def precos_de(produtos) -> dict:
    """Os preços de um vendedor como ficam gravados: {"<produto>": {"preco", "quantidade"}}, só os vendidos."""
    return {str(p["id"]): {"preco": p["preco"], "quantidade": p["quantidade"]}
            for p in produtos or [] if p.get("preco") is not None}


def progresso_preco(base: dict | None, atual: dict | None, alvos: dict) -> dict | None:
    """O % da meta do preço médio na campanha: quanto do aumento de preço pedido o vendedor já fez (decisão do usuário:
    com base R$ 10, meta R$ 20 e preço de agora R$ 15, está em 50%). Com vários produtos, soma em R$ nas quantidades
    vendidas agora: o aumento feito ((preço de agora − o da base) × quantidade) ÷ o pedido ((preço-alvo − o da base) ×
    quantidade). Produto que já estava no alvo na base não pede aumento e só entra se cair abaixo dele (a perda
    desconta); se nenhum pede aumento, o % é o de manter o alvo. Produto sem preço na base ou sem venda agora fica fora.
    base e atual: precos_de(); alvos: {produto: preço-alvo}. None: sem base ou sem venda. produtos: o % de cada um
    (para a página: o caminho até o alvo, ou preço ÷ alvo, até 100%, no que já estava no alvo)."""
    feito = pedido = perda = manter = 0.0
    produtos = {}
    for pid, alvo in alvos.items():
        b = ((base or {}).get(str(pid)) or {}).get("preco")
        x = (atual or {}).get(str(pid)) or {}
        p, q = x.get("preco"), x.get("quantidade") or 0.0
        if b is None or p is None or q <= 0:
            continue
        if b < alvo:
            pedido += q * (alvo - b)
            feito += q * (p - b)
            produtos[str(pid)] = (p - b) / (alvo - b)
        else:
            perda += q * min(p - alvo, 0.0)
            manter += q * alvo
            produtos[str(pid)] = min(p, alvo) / alvo
    if not produtos:
        return None
    if pedido:
        return {"pct": (feito + perda) / pedido, "aumento": feito + perda, "aumento_pedido": pedido, "produtos": produtos}
    return {"pct": (manter + perda) / manter, "aumento": perda, "aumento_pedido": 0.0, "produtos": produtos}


def progresso_preco_juntos(itens) -> float | None:
    """O % da meta do preço médio de vários vendedores juntos (a barra da campanha), pela mesma regra: os aumentos
    feitos ÷ os pedidos, somados em R$. Na média do % de cada um, quem estava a centavos do alvo (e pulou para 700%)
    dominaria a campanha. Sem aumento pedido (todos já estavam no alvo), a média do % de manter. itens: (pct,
    aumento, aumento_pedido) de cada vendedor."""
    itens = [(p, a or 0.0, d or 0.0) for p, a, d in itens if p is not None]
    if not itens:
        return None
    pedido = sum(d for _, _, d in itens)
    return sum(a for _, a, _ in itens) / pedido if pedido else sum(p for p, _, _ in itens) / len(itens)


def medir(cur, c: dict, ids: list[int], inicio: dt.date, ate: dt.date, areas: dict | None = None,
          abrir: str | None = None) -> dict:
    """Numerador e denominador por vendedor e no total (e a abertura pedida, e os avisos)."""
    metrica, forma = c["metrica"], c["parametros"].get("forma")
    if metrica == "efetividade":
        return _efetividade(cur, c, ids, inicio, ate, areas or {}, abrir)
    if metrica == "preco_medio":
        return _precos(cur, c, ids, inicio, ate)
    if forma == "pct_carteira":
        return _pct_carteira(cur, c, ids, inicio, ate, abrir)
    pct_base = metrica == "positivacao" and c["parametros"].get("meta_em") == "pct_base"
    r = _fat(cur, c, ids, inicio, ate, abrir if forma != "crescimento" and not pct_base else None)
    if metrica == "positivacao" and c["parametros"].get("clientes", "todos") == "todos":
        cob = _cobertura(cur, c, ids, inicio, ate, abrir if pct_base else None)
        r.update(cobertura=cob["vend"], cobertura_total=cob["total"], avisos=cob["avisos"])
        if pct_base:  # o valor do indicador é a cobertura
            r["vend"] = {v: _como_valor(x) for v, x in cob["vend"].items()}
            r["total"] = _como_valor(cob["total"])
            if "abertura" in cob:
                r["abertura"] = cob["abertura"]
        return r
    if forma == "crescimento":
        de, a = periodo_base(c["inicio"], c["fim"], c["parametros"]["comparar"])
        base = _fat(cur, c, ids, de, a)
        for vid, v in r["vend"].items():
            v["base"] = base["vend"].get(vid, {}).get("num", 0.0)
        r["base"] = {vid: v["num"] for vid, v in base["vend"].items()}
        r["base_total"] = base["total"]["num"]
    return r


def valor_de(comportamento: str, x: dict | None):
    """O valor do indicador a partir do numerador e do denominador de medir() (soma: o numerador; média: a razão,
    ou o valor que a conta já trouxe, como a média dos dias da efetividade)."""
    if x is None:
        return 0.0 if comportamento == "soma" else None
    if comportamento == "soma":
        return x["num"]
    return x["valor"] if "valor" in x else _div(x["num"], x["den"])


# --- o andamento ------------------------------------------------------------------------------
def _ordem(r: dict):
    return (r["pct"] is None, -(r["pct"] or 0), r["realizado"] is None, -(r["realizado"] or 0), r["nome"])


def calcular(cur, campanha: dict, regras, cal, data_ref: dt.date, permitidos: frozenset[int] | None,
             areas: dict | None = None, abrir: str | None = None) -> dict:
    """Realizado, meta, % e situação de cada vendedor da campanha (só os do acesso de quem vê) e o total. areas: os
    dias de atendimento ({id_area: [dias ISO]}), para a efetividade. abrir: area, segmento ou produto ("padrao" = a
    abertura que o tipo mostra de saída; None = nenhuma). No preço médio, o realizado é o % da meta
    (progresso_preco), com os preços da base de cada vendedor em campanha["vendedores"][i]["base_precos"] e a meta
    própria dele em ["alvos_precos"]."""
    metrica, p = normalizar(campanha["metrica"], campanha.get("parametros"))
    c = {**campanha, "metrica": metrica, "parametros": p, "metas_produto": campanha.get("metas_produto") or []}
    inicio, fim = c["inicio"], c["fim"]
    participantes = c["vendedores"]
    visiveis = [v for v in participantes if permitidos is None or v["id"] in permitidos]
    ate = min(fim, data_ref)
    ids = [v["id"] for v in visiveis]
    unidade = ""
    if p.get("medida") == "volume":
        achadas = unidades(cur, c["filtros"], data_ref)
        unidade = achadas[0] if len(achadas) == 1 else ("" if not achadas else "/".join(achadas))
    desc = descritor(metrica, p, unidade)
    if abrir == "padrao":
        abrir = desc["abrir_padrao"]
    abrir = abrir if abrir in desc["aberturas"] else None
    comportamento, pct_meta = desc["comportamento"], desc["meta_em_pct"]
    crescimento = p.get("forma") == "crescimento"
    m = {"vend": {}, "total": {"num": 0.0, "den": None}, "avisos": []}
    if ids:  # antes do início dá tudo zero, mas o crescimento já mostra a base e a meta
        m = medir(cur, c, ids, inicio, ate, areas, abrir)

    def valor(x: dict | None):
        return valor_de(comportamento, x)

    info = {}
    if ids:
        info = {v: (n, e) for v, n, e in cur.execute(
            f"SELECT id_vendedor, vendedor, equipe FROM vendedores WHERE id_vendedor IN ({_marcas(ids)})", ids).fetchall()}
    alvos = {x["id"]: x["meta"] for x in c["metas_produto"]}
    calendarios: dict[str, dict] = {}
    linhas = []
    for v in visiveis:
        vid = v["id"]
        grupo = regras.grupo_vendedor(vid)
        regiao = Projetor._regiao(regras, vid, grupo)
        cal_v = calendarios.get(regiao) or calendarios.setdefault(regiao, calendario_periodo(cal, inicio, fim, regiao, data_ref))
        meta = c["meta_padrao"] if v["meta"] is None else v["meta"]
        medido = m["vend"].get(vid)
        realizado, extra = valor(medido), {}
        if metrica == "preco_medio":
            base = v.get("base_precos") or {}
            alvos_v = alvos_do_vendedor(alvos, v.get("alvos_precos"))
            prog = progresso_preco(base, precos_de((medido or {}).get("produtos")), alvos_v)
            meta_conta, realizado = 1.0, prog and prog["pct"]
            extra = {"aumento": _redondo((prog or {}).get("aumento")), "aumento_pedido": _redondo((prog or {}).get("aumento_pedido")),
                     "produtos": [{**x, "meta": alvos_v.get(x["id"], x["meta"]), "base": (base.get(str(x["id"])) or {}).get("preco"),
                                   "pct": _redondo((prog or {}).get("produtos", {}).get(str(x["id"])))}
                                  for x in (medido or {}).get("produtos") or []]}
        elif crescimento:
            base = (medido or {}).get("base", m.get("base", {}).get(vid, 0.0))
            meta_conta = base * (1 + meta / 100) if base and meta else 0.0
            extra = {"base": _redondo(base), "crescimento": meta}
        else:
            meta_conta = meta / 100 if pct_meta else meta
        ind = bloco(comportamento, realizado, meta_conta, cal_v)
        nome, equipe = info.get(vid, (f"Vendedor {vid}", NOME_EQUIPE.get(grupo, grupo)))
        if desc["numerador"]:
            extra.update(numerador=_redondo((medido or {}).get("num", 0.0)), denominador=_redondo((medido or {}).get("den", 0.0)))
        if desc.get("media_diaria"):
            extra["dias"] = (medido or {}).get("dias", 0)
        if desc.get("media_mensal"):
            extra["meses"] = (medido or {}).get("meses", 0)
        if "cobertura" in m:
            extra["da_base"] = da_base(m["cobertura"].get(vid))
        linhas.append({"id": vid, "nome": nome, "equipe": equipe, "regiao": regiao, "meta_individual": v["meta"] is not None,
                       **{k: _redondo(x) for k, x in ind.items()}, **extra})
    linhas.sort(key=_ordem)
    situacao = next(iter(calendarios.values()))["situacao"] if calendarios else (
        "fechado" if data_ref >= fim else ("futuro" if data_ref < inicio else "aberto"))
    total = _total(desc, linhas, m, calendarios, situacao, valor)
    saida = {
        "metrica": metrica, "nome_metrica": desc["nome"], "unidade": unidade, "indicador": desc,
        "periodo": {"inicio": inicio.isoformat(), "fim": fim.isoformat(), "ate": ate.isoformat() if ate >= inicio else None},
        "data_ref": data_ref.isoformat(), "situacao": situacao,
        "calendarios": {k: {**x, "ritmo": round(x["ritmo"], 4)} for k, x in calendarios.items()},
        "total": total, "vendedores": linhas, "ocultos": len(participantes) - len(visiveis),
        "avisos": m.get("avisos", []),
    }
    if metrica == "preco_medio":
        saida["produtos"] = m["total"].get("produtos") or []
    if crescimento:
        de, a = periodo_base(inicio, fim, p["comparar"])
        saida["periodo_base"] = {"inicio": de.isoformat(), "fim": a.isoformat()}
    if abrir and "abertura" in m:
        saida["abertura"] = _abertura(abrir, m["abertura"], valor)
    return saida


def _total(desc: dict, linhas: list[dict], m: dict, calendarios: dict, situacao: str, valor) -> dict:
    com_meta = [r for r in linhas if r["meta"]]
    if desc["comportamento"] == "soma":
        meta_total = sum(r["meta"] for r in com_meta)
        real_meta = sum(r["realizado"] for r in com_meta)
        ritmo = (sum(r["meta"] * calendarios[r["regiao"]]["ritmo"] for r in com_meta) / meta_total) if meta_total else 0.0
        t = {
            "realizado": _redondo(sum(r["realizado"] for r in linhas)), "meta": _redondo(meta_total),
            "pct": real_meta / meta_total if meta_total else None, "status": status_soma(real_meta, meta_total, ritmo, situacao),
            "esperado": _redondo(meta_total * (1.0 if situacao == "fechado" else ritmo)) if meta_total else None,
            "bateram": sum(1 for r in com_meta if r["realizado"] >= r["meta"]), "com_meta": len(com_meta),
            "vendedores": len(linhas),
        }
        if desc["formato"] in ("clientes", "produtos"):  # sem repetir entre vendedores
            t["distintos"] = int(m["total"]["num"] or 0)
        if desc["forma"] == "crescimento":
            t["base"] = _redondo(sum(r.get("base") or 0 for r in linhas))
        if "cobertura_total" in m:
            t["da_base"] = da_base(m["cobertura_total"])
        return t
    realizado = valor(m["total"]) if linhas else None
    pesos = [(r["meta"], (r.get("denominador") or 0)) for r in com_meta]
    soma_pesos = sum(d for _, d in pesos)
    if desc["tipo"] == "preco_medio":  # os aumentos feitos ÷ os pedidos, somados, como a barra da campanha
        realizado = progresso_preco_juntos((r["realizado"], r.get("aumento"), r.get("aumento_pedido")) for r in linhas)
        meta_total = 1.0 if com_meta else 0.0
    elif soma_pesos:
        meta_total = sum(mt * d for mt, d in pesos) / soma_pesos
    else:
        meta_total = sum(mt for mt, _ in pesos) / len(pesos) if pesos else 0.0
    if desc["comportamento"] == "acumula_taxa" and realizado is not None and meta_total:
        ritmo = sum(r["meta"] * calendarios[r["regiao"]]["ritmo"] for r in com_meta) / sum(r["meta"] for r in com_meta)
        st = status_soma(realizado, meta_total, ritmo, situacao)
        esperado = meta_total * (1.0 if situacao == "fechado" else ritmo)
    else:
        st, esperado = bloco_taxa(realizado, meta_total, situacao)["status"], None
    t = {
        "realizado": _redondo(realizado), "meta": _redondo(meta_total), "pct": _div(realizado, meta_total) if realizado is not None else None,
        "status": st, "esperado": _redondo(esperado), "com_meta": len(com_meta), "vendedores": len(linhas),
        "bateram": sum(1 for r in com_meta if r["pct"] is not None and round(r["pct"], 3) >= 1),
    }
    if desc["numerador"]:
        t.update(numerador=_redondo(m["total"].get("num", 0.0)), denominador=_redondo(m["total"].get("den") or 0.0))
    if desc.get("media_diaria"):
        t["dias"] = m["total"].get("dias", 0)
    if desc.get("media_mensal"):
        t["meses"] = m["total"].get("meses", 0)
    if "cobertura_total" in m:
        t["da_base"] = da_base(m["cobertura_total"])
    return t


def total_equipe(cur, objetivo: dict, ids: list[int], cal, data_ref: dt.date, regiao: str,
                 areas: dict | None = None) -> dict:
    """Objetivo da região (página Gestão): o indicador da equipe (o total de medir(), sem repetir clientes entre os
    vendedores) contra o alvo da equipe (meta_padrao), com a situação pelo calendário da região. ids: os vendedores
    que contam."""
    metrica, p = normalizar(objetivo["metrica"], objetivo.get("parametros"))
    c = {**objetivo, "metrica": metrica, "parametros": p, "metas_produto": objetivo.get("metas_produto") or []}
    inicio, fim = c["inicio"], c["fim"]
    unidade = ""
    if p.get("medida") == "volume":
        achadas = unidades(cur, c["filtros"], data_ref)
        unidade = achadas[0] if len(achadas) == 1 else ("" if not achadas else "/".join(achadas))
    desc = descritor(metrica, p, unidade)
    m = {"total": {"num": 0.0, "den": None}, "avisos": []}
    if ids:
        m = medir(cur, c, ids, inicio, min(fim, data_ref), areas)
    realizado = valor_de(desc["comportamento"], m["total"])
    meta, extra = c["meta_padrao"], {}
    if metrica == "preco_medio":
        alvo = 1.0
    elif p.get("forma") == "crescimento":
        base = m.get("base_total") or 0.0
        alvo = base * (1 + meta / 100) if base and meta else 0.0
        extra["base"] = _redondo(base)
    else:
        alvo = meta / 100 if desc["meta_em_pct"] else meta
    cal_r = calendario_periodo(cal, inicio, fim, regiao, data_ref)
    ind = bloco(desc["comportamento"], realizado, alvo, cal_r)
    if desc["numerador"]:
        extra.update(numerador=_redondo(m["total"].get("num", 0.0)), denominador=_redondo(m["total"].get("den") or 0.0))
    if desc.get("media_diaria"):
        extra["dias"] = m["total"].get("dias", 0)
    if desc.get("media_mensal"):
        extra["meses"] = m["total"].get("meses", 0)
    if "cobertura_total" in m:
        extra["da_base"] = da_base(m["cobertura_total"])
    return {"indicador": desc, "unidade": unidade, "situacao": cal_r["situacao"], "vendedores": len(ids),
            "calendario": {**cal_r, "ritmo": round(cal_r["ritmo"], 4)}, "avisos": m.get("avisos", []),
            **{k: _redondo(x) for k, x in ind.items()}, **extra}


def _abertura(por: str, linhas: list[dict], valor) -> dict:
    itens = [{"chave": x["chave"], "nome": x["nome"], "valor": _redondo(valor(x)), "numerador": _redondo(x["num"]),
              **({"denominador": _redondo(x["den"])} if x.get("den") is not None else {}),
              **({"dias": x["dias"]} if "dias" in x else {})} for x in linhas]
    itens.sort(key=lambda x: (x["valor"] is None, -(x["valor"] or 0), str(x["nome"])))
    return {"por": por, "rotulo": ABERTURAS[por], "linhas": itens[:MAX_ABERTURA], "mais": max(0, len(itens) - MAX_ABERTURA)}
