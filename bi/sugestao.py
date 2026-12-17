"""Sugestão de Metas (página Sugestão de Metas): a meta do mês seguinte de cada vendedor, por produto.

Meses da conta: o mês da meta é o escolhido na página e o mês base é o anterior a ele. Sem escolher, o mês da meta é o
mês dos dados (o do último dia com venda) e o mês base é o anterior, já fechado. Dá para escolher do 14º mês do
histórico (o mês base precisa do mesmo mês do ano anterior nos dados) até o mês seguinte ao dos dados.

Linha da conta: a conta é feita linha a linha e depois somada. No BA (equipes BA e Edir), a linha é vendedor × área ×
produto; no ES, vendedor × produto, com as áreas juntas.

Quem entra (carteira de hoje): as vendas e devoluções dos clientes que estão hoje no cadastro com o vendedor (também
os inativos e os de pedido bloqueado), com o histórico inteiro deles: o cliente repassado leva o histórico para o
vendedor novo e deixa de contar para o antigo. A área é a área atual do cliente. Ficam fora: cliente sem vendedor no
cadastro; venda a funcionário, fornecedor ou produtor (não tem carteira); produtos marcados como "não conta" nas
Configurações das metas. Os produtos equivalentes de lá contam como um só.

Vendedores da página: os do estado (grupos das Configurações das metas; o BA inclui o Edir) que têm meta lançada (na
METAS.xlsx ou aprovada no painel) no mês da meta ou nos dois anteriores e pelo menos um cliente na carteira, dentro do
acesso de quem vê. "Todos" é a soma desses vendedores, não a do estado inteiro. A meta lançada é exigida porque as
contas internas ainda não configuradas caem no grupo ES e entrariam.

Volume do mês base: é a coluna Volume base. Quantidade das vendas válidas da linha no mês base (nota não cancelada,
pela data da nota) menos a quantidade das devoluções que descontam. Desconta a devolução de motivo marcado nas
Configurações das metas; a devolução cancelada não desconta enquanto a opção de ignorar as canceladas estiver ligada
lá (o padrão). A devolução conta no mês da data de entrada dela, não no mês da venda.

Por faturamento: volume do mês base ÷ faturamentos do mês base. No BA são os faturamentos da área da linha (bloco
"Faturamentos do BA"); no ES, os dias úteis do ES no mês (bloco "Dias úteis do ES").

Sazonalidade: (volume do mês da meta no ano passado ÷ faturamentos dele) ÷ (volume do mês base no ano passado ÷
faturamentos dele), com os volumes da mesma linha. Acima do teto (padrão +20%) fica no teto; abaixo de 1 fica como
está e reduz a meta, sem piso. Vale 1 (não mexe na meta) quando a linha não vendeu, ou ficou zerada ou negativa, no
mês base do ano passado; quando isso aconteceu no mês da meta do ano passado; ou quando falta a contagem de
faturamentos de um dos dois meses. Na tela aparece como variação (+5% é o fator 1,05), e "calculada" é o valor antes
do teto.

Crescimento proposto: 1 + crescimento desejado no ano (padrão 12%, um por estado) − (acumulado do ano ÷ mesmo período
do ano passado − 1). O acumulado (coluna Acumulado) é o volume líquido da linha de janeiro até o mês base sobre os
mesmos meses do ano anterior. O resultado fica entre 0% (piso fixo no código) e o teto (padrão +20%). Com os padrões,
quem cresceu 12% ou mais no acumulado fica com 0% e quem caiu 8% ou mais fica com +20%. Sem venda no acumulado do ano
passado (ou zerado ou negativo): 0%. Exemplo: acumulado de +5% com 12% desejados dá +7%.

Meta em volume: a conta é por faturamento × sazonalidade × faturamentos do mês da meta × crescimento proposto. Depois
ela passa pela faixa (bloco "Faixa (piso e teto)") e, se o administrador ajustou a linha, vale o número dele (bloco
"Ajustes de volume"). A coluna Variação é a meta em volume sobre o volume base.

Efeito dos faturamentos: explica a meta alta sem crescimento. A conta multiplica o ritmo por faturamento pelos
faturamentos do mês da meta. Quando o mês da meta tem mais faturamentos que o mês base, a meta sobe na mesma proporção
antes de qualquer crescimento; quando tem menos, cai. Exemplo: 4 faturamentos no mês base e 5 no mês da meta dão +25%
só por isso. É o cartão Faturamentos (BA) ou o "Efeito na meta" do cartão Dias úteis (ES); nas linhas somadas, é a
média do efeito de cada linha (bloco "Linhas somadas (produto, vendedor, total)").

Faixa (piso e teto): a meta em volume da conta fica entre um piso e um teto (decisão de 03/11/2026). São duas
referências, as duas × os faturamentos do mês da meta: "recente" é a média do ritmo (volume ÷ faturamentos) dos 3
meses até o mês base; "ano passado" é a média do ritmo dos 3 meses em volta do mês da meta no ano passado (o mês
base, o da meta e o seguinte). Piso = a menor referência × (1 − folga do piso; padrão 0%). Teto = a maior referência ×
(1 + teto da faixa; padrão 20%). Abaixo do piso a meta sobe até ele (↑ piso), acima do teto desce até ele (↓ teto),
dentro a conta fica (—). Se os 3 meses do ano passado somam zero, essa referência não conta e piso e teto saem só da
recente. Com a faixa desligada em Configurar, ou sem faturamento no mês da meta, vale a conta.

Médias da faixa: em cada média, o mês sem venda entra como zero (não é pulado), o mês com volume negativo conta como
zero e só o mês sem contagem de faturamentos fica fora da média.

Casos em que a linha fica sem meta ou com meta baixa: são quatro.
- sem volume positivo no mês base (não vendeu, ou as devoluções que descontam igualaram ou passaram as vendas): a
  linha não entra na sugestão e fica sem meta, mesmo tendo vendido no ano passado ou nos meses anteriores; a faixa não
  cria piso para ela. No BA isso vale por área: o produto sem venda numa área no mês base fica sem meta nela;
- produto que começou a vender no mês base: os dois meses anteriores entram como zero na média recente e, sem venda no
  ano passado, só ela conta. A referência fica em 1/3 do ritmo do mês base e o teto, com os 20% do padrão, em cerca de
  40% dele. Exemplo: 300 no mês base com 4 faturamentos e 5 no mês da meta: a conta dá 375 (300 ÷ 4 × 5), a referência
  recente 125 (300 ÷ 4 ÷ 3 × 5) e o teto 150; a meta desce para 150 (↓ teto);
- área do BA sem faturamento no mês base: a linha fica fora (bloco "Faturamentos do BA, áreas fora e ano passado").
  Com faturamento no mês base e nenhum no mês da meta, a linha entra com meta zero;
- queda na sazonalidade: reduz a meta sem piso próprio; só o piso da faixa segura.

Preço médio e meta em R$: preço médio = faturamento bruto das vendas da linha no mês base ÷ quantidade vendida nele,
sem descontar devoluções (decisão de 27/10/2026). Meta em R$ da linha = meta em volume × esse preço. O total de um
vendedor é a soma das linhas dele, e "todos" é a soma dos vendedores.

Base em R$: é a "Base de <mês> (mesma conta)" do cartão Meta sugerida, a "base" do rodapé da tabela e a coluna Base do
Resumo. É o volume do mês base × o mesmo preço médio bruto, só das linhas que entraram na sugestão. Não é o
faturamento do mês: as devoluções saem pelo preço médio das vendas, e ficam fora as linhas sem meta e as áreas sem
faturamento. O crescimento do cartão Meta sugerida e do Resumo é a meta em R$ ÷ essa base − 1.

Linhas somadas (produto, vendedor, total): valem para o produto de vários vendedores ou áreas, a área, o vendedor e o
total.
- volume base, meta em volume, base em R$ e meta em R$ são somas das linhas. Por isso a meta em R$ de uma linha somada
  não é a meta em volume × o preço mostrado: o preço mostrado é o faturamento bruto somado ÷ a quantidade vendida
  somada;
- sazonalidade, crescimento proposto e efeito dos faturamentos são médias ponderadas das linhas: pelo volume base
  quando é o mesmo produto, pela base em R$ quando junta produtos diferentes (área, vendedor, total);
- o acumulado é a soma dos volumes do ano ÷ a soma dos do ano passado, só das linhas que entraram; na área, no
  vendedor e no total, soma produtos de unidades diferentes;
- a coluna Faixa mostra "faixa" quando alguma linha da soma subiu ao piso ou desceu ao teto, e a marca de ajuste diz
  quantas linhas o administrador trocou;
- nas linhas de área e no total a tela não mostra volume, variação nem preço.

Faturamentos do BA: a contagem de uma área num mês vem, nesta ordem: do número ajustado à mão para aquele mês; senão,
do número fixo da área (no padrão, as quinzenais Itamaraju, Teixeira, Itabatã e Posto da Mata, com 2 em todo mês);
senão, da conta automática pelos dias de atendimento da área (Gestão › Configurar). Na conta automática, cada dia de
atendimento é faturado depois do prazo da área, contado em dias úteis do calendário do BA (padrão 1 = o dia útil
seguinte: sexta e sábado → segunda; feriado empurra para o próximo), e contam os faturamentos que caem no mês. O
atendimento em feriado conta. No padrão, as duas áreas de Eunápolis têm prazo de 2 dias úteis. Dia útil aqui é o dia
com expediente no calendário do BA das Configurações das metas: se o sábado valer algum expediente lá, sexta fatura
no sábado, e o dia de meio expediente conta como um dia.

Faturamentos do BA, áreas fora e ano passado: os meses do ano passado são contados com os dias de atendimento, os
prazos e os números fixos de hoje (não com os da época), salvo ajuste à mão daquele mês. Fica fora da sugestão a área
sem dia de atendimento, sem número fixo e sem ajuste no mês base; também o cliente do BA sem área no cadastro ("Sem
área") e a área com ajuste zero no mês base. A página avisa quantas áreas, quantos clientes da carteira e quanto do
mês base (em R$, na conta da base) ficaram fora. Na tabela Por área, a etiqueta ao lado do nome diz quando a contagem
do mês base ou do mês da meta é "ajustado à mão" ou "número fixo".

Dias úteis do ES: no ES os "faturamentos" são os dias úteis do ES no mês inteiro. Saem os domingos e os feriados do ES
que o painel já conhece; os feriados locais e as exceções vêm das Configurações das metas, e o sábado e o dia de meio
expediente contam pela fração configurada lá (sábado: padrão zero). O cartão Dias úteis mostra os do mês base e os do
mês da meta.

Mês base ainda aberto: pode acontecer quando se escolhe o mês seguinte ao dos dados, porque aí o mês base é o mês em
andamento. O volume vai só até a data dos dados, mas é dividido pelos faturamentos do mês inteiro, e o acumulado do
ano compara o mês parcial com o mês cheio do ano passado. Em geral a sugestão fica abaixo do que seria com o mês
fechado, e a página avisa. Aprovar nessa hora guarda o número parcial.

Ajustes de volume: na própria página, só o administrador (bi/ajustes.py). É a meta em volume de uma linha da conta
(BA: vendedor × área × produto, na tabela Por área; ES: vendedor × produto, sem filtro de área) trocada pelo número do
administrador, sem passar pela faixa. A meta em R$ dela é o volume ajustado × o preço médio da linha. Tudo que soma
as linhas (produtos, áreas, vendedores, resumo, aprovação, Assistente) usa o ajuste. A "sugerida" que a tela mostra
ao lado é a conta já dentro da faixa, e é para ela que a linha volta quando o ajuste é apagado. O ajuste só vale
enquanto a linha existe: se ela sai da conta (cliente repassado, área sem faturamento, sem venda no mês base), o
ajuste deixa de entrar e só o administrador vê o aviso.

Filtro de área no ES: a conta do ES é do vendedor × produto inteiro. Com o filtro, a parte da área acompanha a faixa
e o ajuste dele no mesmo %: parte = conta da área ÷ conta do vendedor × produto. Como cada área tem a sua
sazonalidade e o seu crescimento, a soma das áreas pode não fechar com o número sem o filtro.

Aprovação de metas: em Configurar › Aprovação de metas, só o administrador (bi/aprovacao.py). É a meta de cada
vendedor como a sugestão gerou (com a faixa e os ajustes), por produto e com as áreas somadas, para aprovar com o
total, a mussarela (ES) e os clientes editáveis. A aba mostra os vendedores do estado com meta recente; recolhidos, os
do grupo sem meta recente que têm sugestão acima de zero; e os já aprovados que saíram da lista. Os clientes vêm
preenchidos com os clientes ativos da carteira do vendedor no dia 1º do mês da meta, sem os de pedido bloqueado, pelo
histórico da carteira (bi/carteira.py). Se o dia 1º ainda não chegou, vale a carteira da data dos dados. Se o
histórico da carteira não cobre esse dia, vem a META CLIENTE da planilha do mês (e o campo fica vazio para quem não
está nela).

Resumo dos vendedores: todos os vendedores da página, sem os filtros de vendedor e área. Meta lançada é a soma das
linhas de META FATURAMENTO do vendedor no mês da meta: a aprovada no painel, quando há, no lugar da planilha.
"Lançada − sugerida" é ela menos a meta sugerida em R$.

Gráfico Evolução: o volume (ou o faturamento) de cada mês do ano do mês base e do ano anterior, da carteira inteira
dos vendedores escolhidos (e da área do filtro). Entram também as áreas sem faturamento e os produtos que ficaram sem
meta, então o mês base do gráfico pode ser maior que o Volume base da tabela. Em Faturamento, é vendas − devoluções
que descontam, em R$. A linha de sazonalidade do gráfico é de cada mês para o seguinte no ano anterior, por dia útil
do estado e sem teto: não é a mesma conta da coluna Sazonalidade, que é por linha, por faturamento e com teto.

O que é configurável: em Sugestão de Metas › Configurar (tabela regras com nome "sugestao"; padrões em padrao()), o
crescimento desejado no ano, um para o ES e um para o BA (padrão 12%); o teto da sazonalidade (padrão +20%); o teto
do crescimento proposto (padrão +20%); o teto da faixa (padrão 20%) e a folga do piso (padrão 0%), cada um de 0% a
100%; a faixa ligada ou desligada (padrão ligada); as áreas com número fixo de faturamentos (de 1 a 31; padrão: as
quinzenais, com 2); o prazo de faturamento de cada área (de 1 a 5 dias úteis; padrão 1, e 2 nas duas de Eunápolis); e
o ajuste à mão dos faturamentos de uma área num mês (de 0 a 31). Valem assim que são salvos, só para a conta da
sugestão.

O que é fixo no código: o piso de 0% do crescimento proposto; a sazonalidade sem piso; as janelas de 3 meses da
faixa; a regra dos vendedores (meta lançada no mês da meta ou nos dois anteriores); os 40 produtos de maior meta na
resposta ao Assistente.

O que vem de outras telas: de Metas › Configurar (Configurações das metas), os motivos de devolução que descontam, a
opção de ignorar as devoluções canceladas, os produtos equivalentes, os produtos "não conta", o grupo de cada
vendedor e, no calendário, os feriados locais, as exceções e o expediente do sábado (os feriados nacionais e
estaduais já estão no painel); de Gestão › Configurar, os dias de atendimento das áreas.

O que o Assistente recebe: a ferramenta sugestao_metas (para_ia) devolve os mesmos números da página. Sem vendedor,
uma linha por vendedor do acesso (base_rs, meta_sugerida_rs, crescimento, meta_lancada, aprovada_no_painel) e a soma
das metas sugeridas. Com vendedor, os números dele e os produtos (no BA, com as áreas somadas), só os 40 de maior
meta em R$. Os campos crescimento, crescimento_total, sazonalidade, crescimento_proposto e efeito_dos_faturamentos
vêm como variação em fração (0,07 = +7%; 0 = não mexe na meta) e, quando a linha soma várias, como média ponderada.
O campo base_rs é a base em R$ do bloco "Base em R$", não o faturamento do mês. A meta_rs de um produto é a soma das
linhas dele, não meta_volume × preco_medio. O campo faixa diz quantas linhas subiram ao piso ou desceram ao teto;
ajustada diz que o administrador trocou alguma linha, e meta_volume_formula é a conta dentro da faixa, sem o ajuste.

Diferenças em relação ao Power BI (nota histórica): o código não permite conferir estas afirmações. A página nasceu
das páginas "Sugestão de Meta BA", "Sugestão de Meta ES" e "Duplicata de Sugestão de Meta BA" do Power BI; a conta do
ES por produto e a lista de vendedores com meta seguem o que elas faziam (listas fixas de nomes). O preço médio do
Power BI era o líquido de todas as devoluções e dos brindes; aqui é o bruto (decisão de 27/10/2026). O Power BI lia
os faturamentos da planilha "Quantidades Faturamentos.xlsx" e deixava fora as áreas ausentes dela; a conta automática
bate com a planilha em 120 de 140 células, e o resto eram ajustes à mão dela, que as vendas mostraram errados em
parte. O atendimento em feriado conta porque foi o que as vendas de set/26 mostraram, e os 2 dias úteis de Eunápolis
saíram das vendas de abr–out/2026 (atendida na segunda, faturada na quarta em 93% dos clientes). O acumulado do ano
do Power BI ia até o último mês fechado pela data de hoje (o mesmo resultado no uso normal; em janeiro dava +20% para
todos, porque o ano atual vinha vazio); aqui vai até o mês base. A faixa não existia no Power BI: decisão de
03/11/2026, pelo teste contra o realizado de ago–out/26, em que o erro por item caiu de 32% para 26%.
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import re
import threading
from collections import defaultdict

from .aprovacao import distribuir
from .banco import hora
from .configuracao import RegrasNoBanco
from .metas import MESES, Calculadora

ESTADOS = ("ES", "BA")
GRUPOS = {"ES": ("ES",), "BA": ("BA", "EDIR")}
# Quinzenais da planilha "Quantidades Faturamentos.xlsx" do Power BI (2 em todo mês): Itamaraju, Teixeira, Itabatã e
# Posto da Mata.
FIXOS_PBI = {"45": 2, "69": 2, "219": 2, "237": 2, "261": 2, "283": 2, "291": 2, "387": 2, "389": 2}
# Áreas que faturam mais de um dia útil depois do atendimento, pelas vendas de abr–out/2026: Eunápolis (segunda) e
# Eunápolis (terça), atendidas na segunda (dias de Gestão › Configurar) e faturadas na quarta em 93% dos clientes.
PRAZOS_VENDAS = {"207": 2, "209": 2}
MAX_PRAZO = 5
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
MAX_FATURAMENTOS = 31
MAX_PRODUTOS_IA = 40
MAX_AJUSTES = 500  # linhas numa gravação de ajustes de volume
MAX_VOLUME = 1e9
_MES = re.compile(r"^(\d{4})-(\d{2})$")


# --- meses (índice = ano × 12 + mês − 1) ---------------------------------------------------
def indice(d: dt.date) -> int:
    return d.year * 12 + d.month - 1


def ler_mes(texto: str) -> int:
    """'2026-11' -> índice do mês."""
    m = _MES.match(str(texto or "").strip())
    if not m or not 1 <= int(m.group(2)) <= 12:
        raise ValueError(f"mês inválido: {texto!r} (use AAAA-MM)")
    return int(m.group(1)) * 12 + int(m.group(2)) - 1


def texto_mes(i: int) -> str:
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def rotulo_mes(i: int) -> str:
    return f"{MESES[i % 12]} de {i // 12}"


def curto_mes(i: int) -> str:
    return f"{MESES[i % 12][:3]}/{str(i // 12)[2:]}"


def _fim(i: int) -> dt.date:
    a, m = i // 12, i % 12 + 1
    return dt.date(a, m, calendar.monthrange(a, m)[1])


def _vendedores_do_filtro(valor) -> list[int]:
    """Os vendedores do filtro da página, em ordem e sem repetir ([] = todos): um código, "98,113" ou uma lista."""
    if valor is None or valor == "":
        return []
    partes = valor if isinstance(valor, (list, tuple, set)) else str(valor).split(",")
    ids: list[int] = []
    for x in partes:
        if str(x).strip() == "":
            continue
        try:
            v = int(x)
        except (TypeError, ValueError):
            raise ValueError(f"vendedor inválido: {x!r}") from None
        if v not in ids:
            ids.append(v)
    return sorted(ids)


# --- regras da página -----------------------------------------------------------------------
def padrao() -> dict:
    """O que o Power BI fazia: 12% de crescimento no ano, tetos de 20% e as áreas quinzenais da planilha; os prazos de
    faturamento que as vendas mostram; e a faixa de 03/11/2026 (ligada, teto de 20% sobre a maior referência e piso na
    menor, sem folga)."""
    return {"versao": 1, "crescimento": {"ES": 0.12, "BA": 0.12}, "teto_sazonalidade": 0.2, "teto_crescimento": 0.2,
            "faixa": {"ativa": True, "teto": 0.2, "piso": 0.0},
            "fixos": dict(FIXOS_PBI), "prazos": dict(PRAZOS_VENDAS), "ajustes": {}}


def _fracao(valor, nome: str) -> float:
    try:
        x = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{nome}: use um número") from None
    if not 0 <= x <= 1:
        raise ValueError(f"{nome}: use um valor entre 0% e 100%")
    return round(x, 6)


def _area(valor) -> str:
    try:
        return str(int(valor))
    except (TypeError, ValueError):
        raise ValueError(f"código de área inválido: {valor!r}") from None


def _quantidade(valor, nome: str, minimo: int) -> int:
    try:
        n = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{nome}: use um número inteiro") from None
    if n != int(n) or not minimo <= n <= MAX_FATURAMENTOS:
        raise ValueError(f"{nome}: use um número inteiro de {minimo} a {MAX_FATURAMENTOS}")
    return int(n)


def _por_area(d: dict) -> dict:
    return dict(sorted(d.items(), key=lambda kv: int(kv[0])))


def _valida(cfg: dict) -> dict:
    """Confere e normaliza as regras vindas da página; levanta ValueError com a explicação."""
    base = padrao()
    cre = cfg.get("crescimento") or {}
    saida = {
        "versao": 1,
        "crescimento": {e: _fracao(cre.get(e, base["crescimento"][e]), f"crescimento desejado do {e}") for e in ESTADOS},
        "teto_sazonalidade": _fracao(cfg.get("teto_sazonalidade", base["teto_sazonalidade"]), "teto da sazonalidade"),
        "teto_crescimento": _fracao(cfg.get("teto_crescimento", base["teto_crescimento"]),
                                    "teto do crescimento proposto"),
    }
    fx = cfg.get("faixa") or {}  # regras gravadas antes da faixa não têm o campo: vale o padrão
    ativa = fx.get("ativa", base["faixa"]["ativa"])
    if not isinstance(ativa, bool):
        raise ValueError("faixa: use ligada ou desligada")
    saida["faixa"] = {"ativa": ativa, "teto": _fracao(fx.get("teto", base["faixa"]["teto"]), "teto da faixa"),
                      "piso": _fracao(fx.get("piso", base["faixa"]["piso"]), "folga do piso da faixa")}
    fixos = {}
    for a, n in (cfg.get("fixos") or {}).items():
        fixos[_area(a)] = _quantidade(n, f"faturamentos fixos da área {a}", 1)
    saida["fixos"] = _por_area(fixos)
    prazos = {}
    for a, n in (cfg.get("prazos") or {}).items():
        try:
            dias = int(n)
        except (TypeError, ValueError):
            raise ValueError(f"prazo do faturamento da área {a}: use um número inteiro") from None
        if dias != float(n) or not 1 <= dias <= MAX_PRAZO:
            raise ValueError(f"prazo do faturamento da área {a}: use de 1 a {MAX_PRAZO} dias úteis")
        if dias != 1:  # 1 é o padrão: não precisa guardar
            prazos[_area(a)] = dias
    saida["prazos"] = _por_area(prazos)
    ajustes = {}
    for mes, por_area in (cfg.get("ajustes") or {}).items():
        m = texto_mes(ler_mes(mes))
        lista = {_area(a): _quantidade(n, f"faturamentos da área {a} em {m}", 0) for a, n in (por_area or {}).items()}
        if lista:
            ajustes[m] = _por_area(lista)
    saida["ajustes"] = dict(sorted(ajustes.items()))
    return saida


class ConfigSugestao(RegrasNoBanco):
    """Regras da página Sugestão de Metas (tabela regras, nome "sugestao"): crescimento desejado por estado, tetos,
    áreas com número fixo de faturamentos e os ajustes à mão por área e mês ({"2026-09": {"166": 4}})."""

    nome = "sugestao"
    _valida = staticmethod(_valida)

    def _padrao(self) -> dict:
        return padrao()


# --- a conta (funções puras) ---------------------------------------------------------------
def dia_do_faturamento(cal, dia: dt.date, regiao: str, prazo: int = 1) -> dt.date:
    """O prazo-ésimo dia útil depois do atendimento (1 = o dia útil seguinte)."""
    x = dia
    for _ in range(prazo):
        x += dt.timedelta(days=1)
        for _ in range(15):
            if cal.dia(x, regiao)["peso"] > 0:
                break
            x += dt.timedelta(days=1)
    return x


def faturamentos_do_mes(cal, dias: list[int], ano: int, mes: int, regiao: str = "BA", prazo: int = 1) -> int:
    """Quantos faturamentos de uma área caem no mês: cada dia de atendimento (dias ISO, 1 = segunda) é faturado `prazo`
    dias úteis depois, no calendário (prazo 1: sexta e sábado → segunda; feriado empurra para o próximo)."""
    inicio = dt.date(ano, mes, 1)
    fim = inicio.replace(day=calendar.monthrange(ano, mes)[1])
    n, d = 0, inicio - dt.timedelta(days=7 + 3 * prazo)
    while d <= fim:
        if d.isoweekday() in dias and inicio <= dia_do_faturamento(cal, d, regiao, prazo) <= fim:
            n += 1
        d += dt.timedelta(days=1)
    return n


def sazonalidade(vol_base_ly: float, vol_meta_ly: float, fat_base_ly, fat_meta_ly, teto: float) -> tuple:
    """(variação calculada, fator usado): o ritmo do mês da meta sobre o do mês base, no ano passado, por faturamento.
    Sem venda (ou sem faturamento) no ano passado, ou variação ≤ 0: 1. Teto de 1 + teto; abaixo de 1 fica."""
    if not fat_base_ly or not fat_meta_ly:
        return None, 1.0
    ritmo_base = vol_base_ly / fat_base_ly
    if ritmo_base <= 0:
        return None, 1.0
    bruta = (vol_meta_ly / fat_meta_ly) / ritmo_base
    return bruta, (1.0 if bruta <= 0 else min(bruta, 1 + teto))


def crescimento_proposto(acum: float, acum_ly: float, alvo: float, teto: float) -> tuple:
    """(acumulado do ano ÷ mesmo período do ano passado, fator usado): o que falta para o crescimento desejado no ano,
    entre 1 e 1 + teto. Sem venda no acumulado do ano passado: 1."""
    if acum_ly <= 0:
        return None, 1.0
    razao = acum / acum_ly
    return razao, min(max(1 + alvo - (razao - 1), 1.0), 1 + teto)


def faixa_da_meta(formula: float, recentes: list, ano_passado: list, fat_meta, cfg: dict) -> dict | None:
    """A faixa (decisão de 03/11/2026): a meta de volume da conta fica entre um piso e um teto. recentes e ano_passado
    são os ritmos (volume ÷ faturamentos) dos 3 meses até o mês base e dos 3 em volta do mês da meta no ano passado,
    só nos meses com faturamento; as referências são as médias deles × fat_meta (a do ano passado só com venda). Piso =
    menor referência × (1 − folga); teto = maior × (1 + teto). cfg: {"ativa", "teto", "piso"} das regras da página.
    None com a faixa desligada ou sem referência; senão {"recente", "ano_passado" (None sem venda), "piso", "teto",
    "proposta" (a conta dentro da faixa) e "efeito" ("piso", "teto" ou None, quando a conta já estava dentro)}."""
    if not cfg["ativa"] or not fat_meta:
        return None
    refs = {}
    if recentes:
        refs["recente"] = sum(recentes) / len(recentes) * fat_meta
    if ano_passado and sum(ano_passado) > 0:
        refs["ano_passado"] = sum(ano_passado) / len(ano_passado) * fat_meta
    if not refs:
        return None
    piso = (1 - cfg["piso"]) * min(refs.values())
    teto = (1 + cfg["teto"]) * max(refs.values())
    proposta = min(max(formula, piso), teto)
    folga = 1e-9 * max(1.0, abs(formula))
    efeito = "piso" if proposta > formula + folga else "teto" if proposta < formula - folga else None
    return {"recente": refs.get("recente"), "ano_passado": refs.get("ano_passado"), "piso": piso, "teto": teto,
            "proposta": proposta, "efeito": efeito}


class _Soma:
    """Junta linhas da conta (produto de vários vendedores, área, vendedor, total) para a tela."""

    def __init__(self, peso: str):
        self.peso_por = peso  # "vb" (mesmo produto: pelo volume) ou "base_rs" (produtos diferentes: pelo valor)
        self.vb = self.meta = self.base_rs = self.meta_rs = self.bruto = self.qv = self.ya = self.yp = 0.0
        self.p_saz = self.p_cre = self.p_fat = self.peso = 0.0
        self.formula = 0.0  # a meta de volume da conta, antes da faixa e dos ajustes
        self.proposta = 0.0  # a conta dentro da faixa, sem os ajustes
        self.n = self.ajustes = 0
        self.na_faixa = {"piso": 0, "teto": 0}  # linhas que a faixa moveu
        self.ultima = None
        self.fats: set = set()

    def somar(self, ln: dict) -> None:
        for k in ("vb", "meta", "base_rs", "meta_rs", "bruto", "qv", "ya", "yp", "formula", "proposta"):
            setattr(self, k, getattr(self, k) + ln[k])
        self.ajustes += ln["ajuste"] is not None
        if ln["faixa"] and ln["faixa"]["efeito"]:
            self.na_faixa[ln["faixa"]["efeito"]] += 1
        w = max(ln[self.peso_por], 0.0)
        self.p_saz += w * ln["saz"]
        self.p_cre += w * ln["cre"]
        self.p_fat += w * (ln["ft"] / ln["fb"])
        self.peso += w
        self.n += 1
        self.ultima = ln
        self.fats.add((ln["fb"], ln["ft"]))

    def saida(self) -> dict:
        ln, exata = self.ultima, self.n == 1
        media = (lambda x: x / self.peso - 1) if self.peso else (lambda x: None)
        fb, ft = next(iter(self.fats)) if len(self.fats) == 1 else (None, None)
        return {
            "volume_base": self.vb, "meta_volume": self.meta, "base_rs": self.base_rs, "meta_rs": self.meta_rs,
            "preco": self.bruto / self.qv if self.qv > 0 else None,
            "variacao": self.meta / self.vb - 1 if self.vb > 0 else None,
            "crescimento_total": self.meta_rs / self.base_rs - 1 if self.base_rs > 0 else None,
            "sazonalidade": ln["saz"] - 1 if exata else media(self.p_saz),
            "sazonalidade_calculada": ln["saz_bruta"] - 1 if exata and ln["saz_bruta"] is not None else None,
            "acumulado": self.ya / self.yp - 1 if self.yp > 0 else None,
            "crescimento": ln["cre"] - 1 if exata else media(self.p_cre),
            "efeito_faturamentos": media(self.p_fat),
            "faturamentos": {"base": fb, "meta": ft} if fb is not None else None,
            "exata": exata,
            "meta_formula": self.proposta,  # sem o ajuste do administrador: a conta dentro da faixa
            "meta_calculada": self.formula,  # a conta antes da faixa
            "faixa": dict(self.na_faixa), "ajustes": self.ajustes,
            # o que a faixa fez na linha, quando é uma só: efeito (piso, teto ou None) e as referências
            "faixa_linha": ({c: ln["faixa"][c] for c in ("efeito", "recente", "ano_passado", "piso", "teto")}
                            if exata and ln["faixa"] else None),
            # a linha da conta, quando é uma só: a página edita a meta de volume dela (área 0 no ES)
            "linha": ({"vendedor": ln["v"], "area": ln["a"] or 0, "preco": ln["preco"], "ajuste": ln["ajuste"]}
                      if exata else None),
        }


# --- a página --------------------------------------------------------------------------------
class Sugestao:
    def __init__(self, calc: Calculadora, config, areas, nomes, aprovadas=None, ajustes=None):
        """config: ConfigSugestao (ou algo com atual()). areas: função que devolve os dias de atendimento das áreas
        ({id_area: [dias ISO]}, bi/gestao.py). nomes: função com {id_vendedor: nome} (o do cadastro do ERP,
        Calculadora.nomes_vendedores). aprovadas: MetasAprovadas (bi/aprovacao.py), para a aba de aprovação. ajustes:
        AjustesVolume (bi/ajustes.py), os ajustes de volume da página (None = só a fórmula)."""
        self.calc = calc
        self.config = config
        self.areas = areas
        self.nomes = nomes
        self.aprovadas = aprovadas
        self.ajustes = ajustes
        self._trava = threading.Lock()
        self._memo: tuple = (None, None)

    # --- dados -----------------------------------------------------------------------------
    def _conferir(self) -> None:
        cache = self.calc.cache
        if not cache.pronto():
            raise RuntimeError("os dados ainda estão sendo preparados")
        if cache.antigo or cache.sem_detalhe:
            raise RuntimeError("os dados por cliente ainda não chegaram do computador da empresa; a sugestão aparece "
                               "depois da próxima atualização")

    def _dados(self, regras) -> dict:
        """O movimento do cache inteiro ({vendedor do cliente: {(área, produto): {mês: [volume líquido, faturamento
        bruto, volume vendido, faturamento líquido]}}}), as carteiras e os nomes; guardado até o cache ou as regras
        mudarem. Os líquidos descontam as mesmas devoluções (motivos que descontam; canceladas conforme as regras)."""
        cache = self.calc.cache
        chave = (cache.info.get("extraido_em"), cache.info.get("data_ref"), json.dumps(regras.cfg, sort_keys=True))
        with self._trava:
            if self._memo[0] == chave:
                return self._memo[1]
        motivos = sorted(regras.motivos) or [-1]
        canceladas = " AND NOT cancelada" if regras.ignorar_canceladas else ""
        linhas = cache.consulta(f"""
            SELECT c.id_vendedor, COALESCE(d.id_area, 0), m.id_produto, year(m.data) * 12 + month(m.data) - 1,
                   SUM(m.q), SUM(m.bruto), SUM(m.qv), SUM(m.fat)
            FROM (SELECT data, id_cliente, id_produto, quantidade AS q, valor AS bruto, quantidade AS qv, valor AS fat
                  FROM vendas_clientes_itens WHERE tipocliente = 'CLIENTE'
                  UNION ALL
                  SELECT data, id_cliente, id_produto, -quantidade, 0, 0, -valor FROM devolucoes_clientes_itens
                  WHERE tipocliente = 'CLIENTE' AND id_motivo IN ({",".join("?" * len(motivos))}){canceladas}) m
            JOIN clientes c ON c.id = m.id_cliente AND c.id_vendedor > 0
            LEFT JOIN clientes_detalhes d ON d.id = c.id
            GROUP BY ALL""", motivos)
        mov: dict = {}
        for v, a, p, i, q, b, qv, fat in linhas:
            p = regras.produto(p)
            if regras.grupo_produto(p) == "fora":
                continue
            x = mov.setdefault(v, {}).setdefault((a, p), {}).setdefault(i, [0.0, 0.0, 0.0, 0.0])
            x[0] += q
            x[1] += b
            x[2] += qv
            x[3] += fat or 0.0
        dados = {
            "mov": mov,
            "carteira": dict(cache.consulta("SELECT id_vendedor, COUNT(*) FROM clientes WHERE id_vendedor > 0 GROUP BY 1")),
            "clientes_area": {(v, a): n for v, a, n in cache.consulta(
                "SELECT c.id_vendedor, d.id_area, COUNT(*) FROM clientes c JOIN clientes_detalhes d ON d.id = c.id "
                "WHERE c.id_vendedor > 0 AND d.id_area IS NOT NULL GROUP BY 1, 2")},
            "nomes_areas": dict(cache.consulta(
                "SELECT id_area, any_value(area) FROM clientes_detalhes WHERE id_area IS NOT NULL GROUP BY 1")),
            "produtos": {p: (n, u) for p, n, u in cache.consulta("SELECT id, nome, unidade FROM produtos")},
        }
        with self._trava:
            self._memo = (chave, dados)
        return dados

    def _vendedores(self, d: dict, regras, estado: str, permitidos, equipes, i_meta: int,
                    sem_meta: bool = False) -> list[int]:
        """Vendedores do estado com meta (planilha ou aprovada) no mês da meta ou nos dois anteriores e clientes na
        carteira, dentro do acesso. sem_meta: também os do grupo sem meta recente (a aprovação mostra, recolhidos)."""
        com_meta = {m["id_vendedor"] for m in self.calc.metas.dados() if i_meta - 2 <= indice(m["mes"]) <= i_meta}
        return sorted(v for v in d["carteira"]
                      if (sem_meta or v in com_meta) and regras.grupo_vendedor(v) in GRUPOS[estado]
                      and (equipes is None or regras.grupo_vendedor(v) in equipes)
                      and (permitidos is None or v in permitidos))

    def _contexto(self, regras, estado: str) -> dict:
        """O que uma conta usa: as regras da página, o calendário, os dias das áreas e as contagens já feitas."""
        cfg = self.config.atual()
        return {"cfg": cfg, "cal": self.calc.calendario(regras), "estado": estado,
                "dias": self.areas() if estado == "BA" else {}, "memo": {},
                "alvo": cfg["crescimento"][estado], "teto_saz": cfg["teto_sazonalidade"],
                "teto_cre": cfg["teto_crescimento"], "faixa": cfg["faixa"]}

    @staticmethod
    def _faturamentos(k: dict, area: int | None, i: int) -> tuple[int | None, str | None]:
        """(faturamentos, origem) de uma área num mês: o ajuste do mês, o número fixo, ou a conta pelos dias de
        atendimento; (None, None) = área sem dia. No ES (area None), os dias úteis do mês."""
        chave = (area, i)
        if chave in k["memo"]:
            return k["memo"][chave]
        if area is None:
            dias = sum(x["peso"] for x in k["cal"].dias_do_mes(i // 12, i % 12 + 1, k["estado"]))
            r = (dias, "dias_uteis")
        else:
            cfg = k["cfg"]
            ajuste = cfg["ajustes"].get(texto_mes(i), {}).get(str(area))
            if ajuste is not None:
                r = (ajuste, "ajuste")
            elif str(area) in cfg["fixos"]:
                r = (cfg["fixos"][str(area)], "fixo")
            elif k["dias"].get(area):
                r = (faturamentos_do_mes(k["cal"], k["dias"][area], i // 12, i % 12 + 1, "BA",
                                         cfg["prazos"].get(str(area), 1)), "automatico")
            else:
                r = (None, None)
        k["memo"][chave] = r
        return r

    def _ajustes(self, i_meta: int) -> dict[tuple, dict]:
        """Os ajustes de volume do mês da meta ({(vendedor, área, produto): {...}}, área 0 no ES)."""
        if self.ajustes is None:
            return {}
        return self.ajustes.do_mes(dt.date(i_meta // 12, i_meta % 12 + 1, 1))

    def _linhas(self, d: dict, k: dict, vendedores: list[int], area: int | None, i_meta: int) -> tuple[list, dict]:
        """As linhas no grão da conta (BA: vendedor × área × produto; ES: vendedor × produto) com volume no mês base, e
        o que ficou fora no BA por área sem faturamento ({área: R$ do mês base}). formula é a meta de volume da conta;
        proposta, a conta dentro da faixa (faixa: o que faixa_da_meta devolveu, ou None); meta, a proposta ou o ajuste
        do administrador (ajuste, o que foi gravado ou None)."""
        ib, iml = i_meta - 1, i_meta - 12
        ibl = ib - 12
        jan = ib - ib % 12
        es = k["estado"] == "ES"
        ajustes = self._ajustes(i_meta)
        # ES com filtro de área: a faixa e o ajuste são do vendedor × produto inteiro (todas as áreas), e a parte da área
        # acompanha os dois no mesmo %
        cheias = ({(ln["v"], ln["p"]): ln for ln in self._linhas(d, k, vendedores, None, i_meta)[0]}
                  if es and area is not None else {})
        linhas, fora = [], defaultdict(float)
        for v in vendedores:
            grupos = d["mov"].get(v, {})
            if es:  # no ES a conta é por produto: junta as áreas (só a escolhida, com filtro)
                juntos: dict = {}
                for (a, p), meses in grupos.items():
                    if area is not None and a != area:
                        continue
                    alvo = juntos.setdefault((None, p), {})
                    for i, x in meses.items():
                        y = alvo.setdefault(i, [0.0] * len(x))
                        for j, valor in enumerate(x):
                            y[j] += valor
                itens = juntos.items()
            else:
                itens = [(ap, m) for ap, m in grupos.items() if area is None or ap[0] == area]
            for (a, p), meses in itens:
                base = meses.get(ib)
                if not base or base[0] <= 0:
                    continue
                vb, bruto, qv = base[:3]
                preco = bruto / qv if qv > 0 else 0.0
                fb, ft, fbl, ftl = (self._faturamentos(k, a, i)[0] for i in (ib, i_meta, ibl, iml))
                if not fb:  # área sem dia de atendimento (ou sem faturamento no mês base): fica fora
                    fora[a] += vb * preco
                    continue
                vol = lambda i: meses[i][0] if i in meses else 0.0  # noqa: E731
                vly, vly1 = vol(ibl), vol(iml)
                ya = sum(vol(i) for i in range(jan, ib + 1))
                yp = sum(vol(i) for i in range(jan - 12, ibl + 1))
                saz_bruta, saz = sazonalidade(vly, vly1, fbl, ftl, k["teto_saz"])
                acum, cre = crescimento_proposto(ya, yp, k["alvo"], k["teto_cre"])
                formula = vb / fb * saz * (ft or 0) * cre
                cheia = cheias.get((v, p))
                if cheia is not None:  # a parte da área, no mesmo % da linha inteira do vendedor × produto
                    parte = formula / cheia["formula"] if cheia["formula"] > 0 else 0.0
                    proposta, meta, ajuste = cheia["proposta"] * parte, cheia["meta"] * parte, cheia["ajuste"]
                    faixa = cheia["faixa"] and {c: x * parte if isinstance(x, float) else x
                                                for c, x in cheia["faixa"].items()}
                else:
                    # ritmo (volume ÷ faturamentos) de um mês, para as referências da faixa; None sem faturamento
                    ritmo = lambda i: ((max(vol(i), 0.0) / self._faturamentos(k, a, i)[0])  # noqa: E731
                                       if self._faturamentos(k, a, i)[0] else None)
                    recentes = [r for r in (ritmo(i) for i in (ib - 2, ib - 1, ib)) if r is not None]
                    ano = [r for r in (ritmo(i) for i in (ibl, iml, iml + 1)) if r is not None]
                    faixa = faixa_da_meta(formula, recentes, ano, ft or 0, k["faixa"])
                    proposta = faixa["proposta"] if faixa else formula
                    ajuste = ajustes.get((v, 0 if es else a, p))
                    meta = proposta if ajuste is None else ajuste["volume"]
                linhas.append({"v": v, "a": a, "p": p, "vb": vb, "vly": vly, "vly1": vly1, "ya": ya, "yp": yp,
                               "bruto": bruto, "qv": qv, "fb": fb, "ft": ft or 0, "fbl": fbl, "ftl": ftl,
                               "saz_bruta": saz_bruta, "saz": saz, "acum": acum, "cre": cre, "meta": meta,
                               "formula": formula, "proposta": proposta, "faixa": faixa, "ajuste": ajuste,
                               "preco": preco, "base_rs": vb * preco, "meta_rs": meta * preco})
        return linhas, dict(fora)

    # --- a página -----------------------------------------------------------------------------
    def meses_possiveis(self) -> tuple[int, int]:
        """(primeiro, último) mês da meta: o mês base precisa do mesmo mês no ano anterior dentro do cache, e o último
        é o mês seguinte ao dos dados."""
        cache = self.calc.cache
        inicio = dt.date.fromisoformat(cache.info.get("inicio") or "2024-01-01")
        return indice(inicio) + 13, indice(cache.data_ref()) + 1

    def calcular(self, estado: str | None = None, mes: str | None = None, vendedor=None, area=None,
                 permitidos: set[int] | None = None, equipes: set[str] | None = None, admin: bool | None = None) -> dict:
        """estado: ES ou BA (vazio = o primeiro do acesso); mes: o mês da meta, AAAA-MM (vazio = o mês dos dados);
        vendedor/area: filtros (vazio = todos; vendedor pode ser um código, "98,113" ou uma lista, e a página soma os
        escolhidos). permitidos/equipes: o que o usuário vê (None = sem limite). admin: quem vê os avisos do
        administrador (None = quem não tem limite; um visualizador com todos os vendedores não vê)."""
        self._conferir()
        regras = self.calc.regras()
        d = self._dados(regras)
        cache = self.calc.cache
        data_ref = cache.data_ref()
        primeiro, ultimo = self.meses_possiveis()
        i_meta = ler_mes(mes) if mes else indice(data_ref)
        if not primeiro <= i_meta <= ultimo:
            raise ValueError(f"escolha um mês da meta entre {curto_mes(primeiro)} e {curto_mes(ultimo)}")
        ib = i_meta - 1
        estados = [e for e in ESTADOS if self._vendedores(d, regras, e, permitidos, equipes, i_meta)]
        if not estados:
            raise PermissionError("seu acesso não inclui vendedores do ES nem do BA com meta (aprovada no painel ou da "
                                  "planilha) neste mês ou nos dois anteriores; fale com o administrador")
        estado = (estado or estados[0]).upper()
        if estado not in ESTADOS:
            raise ValueError(f"estado inválido: {estado}")
        if estado not in estados:
            raise PermissionError(f"seu acesso não inclui vendedores do {estado}")
        todos = self._vendedores(d, regras, estado, permitidos, equipes, i_meta)
        nomes = self.nomes()
        nome = lambda v: nomes.get(v) or f"Vendedor {v}"  # noqa: E731
        filtro = _vendedores_do_filtro(vendedor)
        for v in filtro:
            if v not in todos:
                raise ValueError(f"o vendedor {v} não está entre os vendedores do {estado} do seu acesso")
        area = int(area) if area not in (None, "") else None
        escolhidos = filtro or todos
        k = self._contexto(regras, estado)
        linhas, fora = self._linhas(d, k, escolhidos, area, i_meta)

        total = _Soma("base_rs")
        produtos: dict[int, _Soma] = defaultdict(lambda: _Soma("vb"))
        por_area: dict[int, _Soma] = defaultdict(lambda: _Soma("base_rs"))
        area_prod: dict[tuple, _Soma] = defaultdict(lambda: _Soma("vb"))
        for ln in linhas:
            total.somar(ln)
            produtos[ln["p"]].somar(ln)
            if estado == "BA":
                por_area[ln["a"]].somar(ln)
                area_prod[(ln["a"], ln["p"])].somar(ln)
        produto = lambda p: {"id": p, "nome": d["produtos"].get(p, (f"Produto {p}", ""))[0],  # noqa: E731
                             "unidade": d["produtos"].get(p, ("", ""))[1] or ""}
        nome_area = lambda a: d["nomes_areas"].get(a) or ("Sem área" if not a else f"Área {a}")  # noqa: E731
        ordem = lambda s: -s.meta_rs  # noqa: E731
        tabela = [{**produto(p), **s.saida()} for p, s in sorted(produtos.items(), key=lambda x: ordem(x[1]))]
        areas = []
        if estado == "BA":
            for a, s in sorted(por_area.items(), key=lambda x: ordem(x[1])):
                filhos = sorted(((p, x) for (aa, p), x in area_prod.items() if aa == a), key=lambda x: ordem(x[1]))
                origem = {texto_mes(i): self._faturamentos(k, a, i)[1] for i in (ib, i_meta)}
                areas.append({"id": a, "nome": nome_area(a), **s.saida(), "origem": origem,
                              "produtos": [{**produto(p), **x.saida()} for p, x in filhos]})

        # Resumo: todos os vendedores do estado do acesso, sem os filtros de vendedor e área, com a meta lançada (a da
        # METAS.xlsx ou a aprovada no painel, que a substitui).
        linhas_resumo = linhas if (not filtro and area is None) else self._linhas(d, k, todos, None, i_meta)[0]
        por_vendedor: dict[int, _Soma] = defaultdict(lambda: _Soma("base_rs"))
        for ln in linhas_resumo:
            por_vendedor[ln["v"]].somar(ln)
        mes_meta = dt.date(i_meta // 12, i_meta % 12 + 1, 1)
        lancadas: dict[int, float] = defaultdict(float)
        aprovadas = set()
        for m in self.calc.metas.dados():
            if m["mes"] == mes_meta and m["id_vendedor"] in todos:
                lancadas[m["id_vendedor"]] += m["meta_fat"]
                if m.get("aprovada"):
                    aprovadas.add(m["id_vendedor"])
        resumo = []
        for v in todos:
            s = por_vendedor.get(v)
            meta_rs = s.meta_rs if s else 0.0
            resumo.append({"id": v, "nome": nome(v), "equipe": regras.grupo_vendedor(v),
                           "base_rs": s.base_rs if s else 0.0, "meta_rs": meta_rs,
                           "crescimento": (meta_rs / s.base_rs - 1) if s and s.base_rs > 0 else None,
                           "meta_lancada": lancadas.get(v), "aprovada": v in aprovadas,
                           "diferenca": (lancadas[v] - meta_rs) if v in lancadas else None})
        resumo.sort(key=lambda r: (-r["meta_rs"], r["nome"]))

        avisos = list(self.calc.avisos())
        if data_ref < _fim(ib):
            avisos.append(f"O mês base ({rotulo_mes(ib)}) ainda não fechou: a sugestão usa só as vendas até "
                          f"{data_ref:%d/%m/%Y} e fica abaixo do que seria com o mês inteiro.")
        fora_info = None
        if fora:
            clientes = sum(d["clientes_area"].get((v, a), 0) for v in escolhidos for a in fora)
            nomes_fora = sorted(nome_area(a) for a in fora)
            fora_info = {"base_rs": sum(fora.values()), "clientes": clientes,
                         "areas": [{"id": a, "nome": nome_area(a), "base_rs": r} for a, r in
                                   sorted(fora.items(), key=lambda x: -x[1])]}
            lista = ", ".join(nomes_fora[:3]) + (f" e mais {len(nomes_fora) - 3}" if len(nomes_fora) > 3 else "")
            valor = f"{sum(fora.values()):,.0f}".replace(",", ".")
            avisos.append(f"{len(fora)} área{'s' if len(fora) > 1 else ''} sem dia de atendimento "
                          f"{'ficaram' if len(fora) > 1 else 'ficou'} fora da sugestão ({lista}): {clientes} "
                          f"cliente{'s' if clientes != 1 else ''} da carteira e R$ {valor} no mês base. Marque os dias "
                          "em Gestão › Configurar.")
        if self.ajustes is not None and self.ajustes.aviso:
            avisos.append(self.ajustes.aviso)
        do_admin = admin if admin is not None else (permitidos is None and equipes is None)
        if do_admin:  # o administrador vê os ajustes que a conta não usa mais
            presentes = {(ln["v"], ln["a"] or 0, ln["p"]) for ln in linhas_resumo}
            do_estado = set(todos)
            perdidos = [c for c in self._ajustes(i_meta) if c[0] in do_estado and c not in presentes]
            if perdidos:
                n = len(perdidos)
                avisos.append(f"{n} ajuste{'s' if n > 1 else ''} de volume de {rotulo_mes(i_meta)} "
                              f"{'não entram' if n > 1 else 'não entra'} na sugestão: a linha saiu da conta (cliente "
                              "repassado, área sem faturamento ou sem venda no mês base).")

        areas_opcao = sorted({a for (v, a) in d["clientes_area"] if v in escolhidos}, key=nome_area)
        return {
            "estado": estado,
            "estados": estados,
            "data_ref": data_ref.isoformat(),
            "mes": {"meta": texto_mes(i_meta), "base": texto_mes(ib), "rotulo_meta": rotulo_mes(i_meta),
                    "rotulo_base": rotulo_mes(ib), "curto_meta": curto_mes(i_meta), "curto_base": curto_mes(ib),
                    "base_fechado": data_ref >= _fim(ib)},
            # vendedores: os escolhidos ([] = todos); vendedor: o escolhido quando é um só (senão None)
            "filtros": {"vendedor": filtro[0] if len(filtro) == 1 else None, "vendedores": filtro, "area": area},
            "opcoes": {
                "vendedores": [{"id": v, "nome": nome(v), "equipe": regras.grupo_vendedor(v)} for v in todos],
                "areas": [{"id": a, "nome": nome_area(a)} for a in areas_opcao],
                "meses": [{"valor": texto_mes(i), "rotulo": rotulo_mes(i)} for i in range(ultimo, primeiro - 1, -1)],
            },
            "cartoes": total.saida() if linhas else None,
            "dias": ({"base": self._faturamentos(k, None, ib)[0], "meta": self._faturamentos(k, None, i_meta)[0]}
                     if estado == "ES" else None),
            "produtos": tabela,
            "areas": areas,
            "grafico": self._grafico(d, k, escolhidos, area, ib, {r["id"] for r in tabela}),
            "resumo": resumo,
            "fora": fora_info,
            "avisos": avisos,
            "parametros": self._parametros(k, i_meta),
            # o administrador pode ajustar a meta de volume das linhas (com o banco no ar)
            "ajustes": {"disponivel": self.ajustes is not None and not self.ajustes.aviso},
        }

    def _grafico(self, d: dict, k: dict, vendedores: list[int], area, ib: int, produtos: set[int]) -> dict:
        """Volume de cada mês do ano do mês base e do ano anterior (total e por produto da tabela) e a sazonalidade de
        cada mês para o seguinte, no ano anterior, por dia útil do estado (sem o teto). Em "faturamento", o mesmo com o
        faturamento líquido (vendas − as devoluções que descontam do volume), e a sazonalidade dele."""
        jan = ib - ib % 12
        inicio, ultimo = jan - 12, indice(self.calc.cache.data_ref())
        series: dict = defaultdict(lambda: [0.0] * 25)  # jan do ano anterior até jan do ano seguinte
        reais: dict = defaultdict(lambda: [0.0] * 25)
        for v in vendedores:
            for (a, p), meses in d["mov"].get(v, {}).items():
                if area is not None and a != area:
                    continue
                for i, x in meses.items():
                    if inicio <= i <= inicio + 24:
                        series["total"][i - inicio] += x[0]
                        reais["total"][i - inicio] += x[3]
                        if p in produtos:
                            series[p][i - inicio] += x[0]
                            reais[p][i - inicio] += x[3]
        regiao = k["estado"]
        dias = [sum(x["peso"] for x in k["cal"].dias_do_mes(i // 12, i % 12 + 1, regiao)) for i in range(inicio, inicio + 13)]

        def serie(s: list) -> dict:
            saz = []
            for m in range(12):
                a, b = s[m], s[m + 1]
                saz.append((b / dias[m + 1]) / (a / dias[m]) - 1 if a > 0 and b > 0 and dias[m] and dias[m + 1] else None)
            return {"atual": [s[12 + m] if jan + m <= ultimo else None for m in range(12)],
                    "anterior": s[:12], "sazonalidade": saz}

        return {"ano": jan // 12, "base": ib % 12, "meta": (ib + 1) % 12 if (ib + 1) // 12 == jan // 12 else None,
                "total": serie(series["total"]),
                "produtos": {str(p): serie(series[p]) for p in produtos if p in series},
                "faturamento": {"total": serie(reais["total"]),
                                "produtos": {str(p): serie(reais[p]) for p in produtos if p in reais}}}

    def _parametros(self, k: dict, i_meta: int) -> dict:
        ib = i_meta - 1
        jan = ib - ib % 12
        return {"crescimento": k["alvo"], "teto_sazonalidade": k["teto_saz"], "teto_crescimento": k["teto_cre"],
                # a faixa: as regras e os meses das duas referências
                "faixa": {**k["faixa"], "recente": {"de": curto_mes(ib - 2), "ate": curto_mes(ib)},
                          "ano_passado": {"de": curto_mes(ib - 12), "ate": curto_mes(i_meta - 11)}},
                "acumulado": {"de": curto_mes(jan), "ate": curto_mes(ib), "de_ly": curto_mes(jan - 12),
                              "ate_ly": curto_mes(ib - 12)},
                "base_ly": curto_mes(ib - 12), "meta_ly": curto_mes(i_meta - 12),
                "grao": "vendedor × área × produto" if k["estado"] == "BA" else "vendedor × produto",
                "faturamentos": "da área" if k["estado"] == "BA" else "dias úteis do ES"}

    # --- Assistente ------------------------------------------------------------------------------
    def para_ia(self, estado: str, mes: str | None = None, vendedor: int | None = None, produtos: bool = False,
                permitidos: set[int] | None = None, equipes: set[str] | None = None) -> dict:
        """A sugestão enxuta para a ferramenta sugestao_metas: o resumo dos vendedores do estado ou, com vendedor, os
        números dele (e os produtos, com produtos=True ou com vendedor)."""
        r = self.calcular(estado, mes, vendedor, None, permitidos, equipes)
        p = r["parametros"]
        fx = p["faixa"]
        faixa = ((f" Faixa: a meta de volume de cada linha fica entre o piso ({1 - fx['piso']:.0%} da menor referência) "
                  f"e o teto ({1 + fx['teto']:.0%} da maior); referências = média do ritmo por faturamento de "
                  f"{fx['recente']['de']} a {fx['recente']['ate']} e a de {fx['ano_passado']['de']} a "
                  f"{fx['ano_passado']['ate']}, × faturamentos do mês da meta (faixa nos produtos = quantas linhas "
                  "subiram ao piso ou desceram ao teto).") if fx["ativa"] else " Faixa (piso e teto) desligada.")
        saida = {
            "estado": r["estado"], "mes_da_meta": r["mes"]["rotulo_meta"], "mes_base": r["mes"]["rotulo_base"],
            "regra": (f"meta por {p['grao']}: volume do mês base ÷ faturamentos ({p['faturamentos']}) × sazonalidade "
                      f"(ano passado, teto de +{p['teto_sazonalidade']:.0%}) × faturamentos do mês da meta × crescimento "
                      f"proposto ({p['crescimento']:.0%} no ano menos o acumulado de {p['acumulado']['de']} a "
                      f"{p['acumulado']['ate']}, entre 0% e +{p['teto_crescimento']:.0%}); R$ = volume × preço médio "
                      "bruto do mês base. Carteira atual de cada vendedor. O administrador pode trocar a meta de "
                      "volume de uma linha na página (ajustada = true; meta_volume_formula é a da conta, com a faixa)."
                      + faixa),
        }
        enxuto = lambda x: round(x, 4) if isinstance(x, float) else x  # noqa: E731
        if vendedor is None:
            saida["vendedores"] = [{"id": v["id"], "vendedor": v["nome"], "base_rs": enxuto(v["base_rs"]),
                                    "meta_sugerida_rs": enxuto(v["meta_rs"]), "crescimento": enxuto(v["crescimento"]),
                                    "meta_lancada": enxuto(v["meta_lancada"]),
                                    "aprovada_no_painel": v["aprovada"]} for v in r["resumo"]]
            saida["total_meta_sugerida_rs"] = enxuto(sum(v["meta_rs"] for v in r["resumo"]))
        else:
            c = r["cartoes"] or {}
            v = next((x for x in r["resumo"] if x["id"] == vendedor), {})
            saida["vendedor"] = {"id": vendedor, "nome": v.get("nome"), "meta_sugerida_rs": enxuto(c.get("meta_rs")),
                                 "base_rs": enxuto(c.get("base_rs")), "crescimento_total": enxuto(c.get("crescimento_total")),
                                 "sazonalidade_media": enxuto(c.get("sazonalidade")),
                                 "crescimento_proposto_medio": enxuto(c.get("crescimento")),
                                 "efeito_dos_faturamentos": enxuto(c.get("efeito_faturamentos")),
                                 "meta_lancada": enxuto(v.get("meta_lancada")),
                                 "aprovada_no_painel": v.get("aprovada", False)}
        if produtos or vendedor is not None:
            saida["produtos"] = [{"id": x["id"], "produto": x["nome"], "unidade": x["unidade"],
                                  "volume_base": enxuto(x["volume_base"]), "meta_volume": enxuto(x["meta_volume"]),
                                  "preco_medio": enxuto(x["preco"]), "meta_rs": enxuto(x["meta_rs"]),
                                  "sazonalidade": enxuto(x["sazonalidade"]), "crescimento_proposto": enxuto(x["crescimento"]),
                                  **({"faixa": x["faixa"]} if x["faixa"]["piso"] or x["faixa"]["teto"] else {}),
                                  **({"ajustada": True, "meta_volume_formula": enxuto(x["meta_formula"])}
                                     if x["ajustes"] else {})}
                                 for x in r["produtos"][:MAX_PRODUTOS_IA]]
            if len(r["produtos"]) > MAX_PRODUTOS_IA:
                saida["aviso_produtos"] = f"{len(r['produtos'])} produtos; mostrando os {MAX_PRODUTOS_IA} de maior meta"
        if r["avisos"]:
            saida["avisos"] = r["avisos"]
        return saida

    # --- configuração ----------------------------------------------------------------------------
    def _dias_de_faturamento(self, areas: list[int]) -> dict[int, list[dict]]:
        """Em que dias da semana cada área faturou nos últimos 6 meses (os 3 mais comuns, pela soma dos clientes
        atendidos em cada dia): para quem configura ver quando o prazo não bate com as vendas."""
        if not areas:
            return {}
        data_ref = self.calc.cache.data_ref()
        linhas = self.calc.cache.consulta(
            f"SELECT d.id_area, isodow(v.data), COUNT(*) FROM vendas_clientes v JOIN clientes_detalhes d ON d.id = v.id_cliente "
            f"WHERE v.tipocliente = 'CLIENTE' AND v.data BETWEEN ? AND ? AND d.id_area IN ({','.join('?' * len(areas))}) "
            "GROUP BY 1, 2", [data_ref - dt.timedelta(days=183), data_ref, *areas])
        por_area: dict[int, dict[int, int]] = defaultdict(dict)
        for a, dia, n in linhas:
            por_area[a][dia] = n
        saida = {}
        for a, contagem in por_area.items():
            total = sum(contagem.values())
            saida[a] = [{"dia": DIAS_SEMANA[d - 1], "pct": n / total}
                        for d, n in sorted(contagem.items(), key=lambda x: -x[1])[:3]]
        return saida

    def config_dados(self, mes: str | None = None) -> dict:
        """Para Configurar: as regras, o padrão e as áreas dos vendedores do BA com a contagem dos 4 meses da conta do
        mês da meta escolhido (automática, fixa e ajustada)."""
        self._conferir()
        regras = self.calc.regras()
        d = self._dados(regras)
        primeiro, ultimo = self.meses_possiveis()
        i_meta = ler_mes(mes) if mes else indice(self.calc.cache.data_ref())
        if not primeiro <= i_meta <= ultimo:
            raise ValueError(f"escolha um mês da meta entre {curto_mes(primeiro)} e {curto_mes(ultimo)}")
        meses = [i_meta - 1, i_meta, i_meta - 13, i_meta - 12]  # base, meta, base e meta do ano passado
        ba = set(self._vendedores(d, regras, "BA", None, None, i_meta))
        cfg = self.config.atual()
        nomes = self.nomes()
        dias = self.areas()
        cal = self.calc.calendario(regras)
        por_area: dict[int, dict] = {}
        for (v, a), n in d["clientes_area"].items():
            if v in ba:
                x = por_area.setdefault(a, {"clientes": 0, "vendedores": set()})
                x["clientes"] += n
                x["vendedores"].add(nomes.get(v) or f"Vendedor {v}")
        citadas = ({int(a) for a in cfg["fixos"]} | {int(a) for a in cfg["prazos"]}
                   | {int(a) for m in cfg["ajustes"].values() for a in m})
        observado = self._dias_de_faturamento(sorted(set(por_area) | citadas))
        areas = []
        for a in sorted(set(por_area) | citadas, key=lambda x: (d["nomes_areas"].get(x) or "").upper()):
            info = por_area.get(a, {"clientes": 0, "vendedores": set()})
            dd = dias.get(a)  # None = pendente; [] = área não atendida
            areas.append({
                "id": a, "nome": d["nomes_areas"].get(a) or f"Área {a}", "dias": dd,
                "clientes": info["clientes"], "vendedores": sorted(info["vendedores"])[:4],
                # a contagem automática com o prazo de 1 a MAX_PRAZO dias (a tela mostra a do prazo do rascunho)
                "automatico": {str(pz): {texto_mes(i): (faturamentos_do_mes(cal, dd, i // 12, i % 12 + 1, "BA", pz)
                                                        if dd else None) for i in meses}
                               for pz in range(1, MAX_PRAZO + 1)},
                "faturamento_observado": observado.get(a, []),
            })
        return {"config": cfg, "padrao": padrao(), "areas": areas,
                "mes": texto_mes(i_meta), "meses": [{"valor": texto_mes(i), "rotulo": curto_mes(i)} for i in meses],
                "papeis": ["base", "meta", "base_ly", "meta_ly"],
                "opcoes_meses": [{"valor": texto_mes(i), "rotulo": rotulo_mes(i)} for i in range(ultimo, primeiro - 1, -1)]}

    # --- aprovação de metas ------------------------------------------------------------------------
    def _por_vendedor(self, d: dict, k: dict, regras, vendedores: list[int], i_meta: int) -> dict[int, dict]:
        """A sugestão de cada vendedor por produto (no BA, as áreas somadas), para aprovar: {v: {"fat", "mus",
        "produtos": [{id, produto, unidade, grupo, volume_sugerido, preco}]}}. O preço é o da soma (meta R$ ÷ meta de
        volume), para que volume × preço dê a meta R$ do produto."""
        linhas, _ = self._linhas(d, k, vendedores, None, i_meta)
        soma: dict[tuple, list] = defaultdict(lambda: [0.0, 0.0])
        for ln in linhas:
            x = soma[(ln["v"], ln["p"])]
            x[0] += ln["meta"]
            x[1] += ln["meta_rs"]
        saida = {v: {"fat": 0.0, "mus": 0.0, "produtos": []} for v in vendedores}
        for (v, p), (vol, rs) in soma.items():
            if vol <= 0 or rs <= 0:
                continue
            grupo = "mussarela" if regras.grupo_produto(p) == "mussarela" else "outras"
            nome, unidade = d["produtos"].get(p, (f"Produto {p}", ""))
            s = saida[v]
            s["fat"] += rs
            s["mus"] += rs if grupo == "mussarela" else 0.0
            s["produtos"].append({"id": p, "produto": nome, "unidade": unidade or "", "grupo": grupo,
                                  "volume_sugerido": vol, "preco": rs / vol})
        for s in saida.values():
            s["produtos"].sort(key=lambda x: -x["volume_sugerido"] * x["preco"])
        return saida

    def _clientes_no_dia(self, i_meta: int) -> tuple[dict[int, int], dict]:
        """({vendedor: clientes}, {dia, fonte}): os clientes ativos da carteira no dia 1º do mês da meta, sem os de
        pedido bloqueado, pelo histórico da carteira (bi/carteira.py), o número que a META CLIENTE da planilha
        acompanha. Se o dia 1º ainda não chegou, a carteira da data dos dados (fonte "carteira_hoje"); antes do
        histórico, a META CLIENTE da planilha do mês (fonte "planilha")."""
        cache = self.calc.cache
        dia1 = dt.date(i_meta // 12, i_meta % 12 + 1, 1)
        dia = min(dia1, cache.data_ref())
        inicio = cache.consulta("SELECT min(data) FROM carteira_retratos")[0][0]
        if inicio and inicio <= dia:
            n = dict(cache.consulta(
                "WITH t AS (SELECT * FROM clientes_vigencias WHERE de <= ? AND (ate IS NULL OR ate >= ?) "
                "QUALIFY row_number() OVER (PARTITION BY id_cliente ORDER BY de DESC) = 1) "
                "SELECT id_vendedor, COUNT(*) FROM t WHERE NOT bloqueado AND id_vendedor IS NOT NULL GROUP BY 1",
                [dia, dia]))
            return n, {"dia": dia.isoformat(), "fonte": "carteira" if dia == dia1 else "carteira_hoje"}
        n: dict[int, int] = defaultdict(int)
        for m in getattr(self.calc.metas, "planilha", self.calc.metas).dados():
            if m["mes"] == dia1:
                n[m["id_vendedor"]] += int(m["meta_cli"])
        return dict(n), {"dia": dia1.isoformat(), "fonte": "planilha"}

    def _base_aprovacao(self, estado: str | None, mes: str | None) -> dict:
        """O que a aba e a gravação usam: os vendedores (os da página, os do grupo sem meta recente que venderam no mês
        base e os aprovados que saíram da lista), a sugestão de cada um, os clientes do dia 1º, a planilha e o que já
        foi aprovado no mês."""
        if self.aprovadas is None:
            raise RuntimeError("a aprovação de metas precisa do banco de dados")
        self._conferir()
        regras = self.calc.regras()
        d = self._dados(regras)
        data_ref = self.calc.cache.data_ref()
        primeiro, ultimo = self.meses_possiveis()
        i_meta = ler_mes(mes) if mes else indice(data_ref)
        if not primeiro <= i_meta <= ultimo:
            raise ValueError(f"escolha um mês da meta entre {curto_mes(primeiro)} e {curto_mes(ultimo)}")
        estado = (estado or "BA").upper()
        if estado not in ESTADOS:
            raise ValueError(f"estado inválido: {estado}")
        dia1 = dt.date(i_meta // 12, i_meta % 12 + 1, 1)
        lista = self._vendedores(d, regras, estado, None, None, i_meta)
        outros = [v for v in self._vendedores(d, regras, estado, None, None, i_meta, sem_meta=True) if v not in lista]
        sugestao = self._por_vendedor(d, self._contexto(regras, estado), regras, lista + outros, i_meta)
        outros = [v for v in outros if sugestao[v]["fat"] > 0]  # sem venda no mês base: contas internas, inativos
        registros = self.aprovadas.do_mes(dia1)
        fora = sorted(v for v, r in registros.items()
                      if r["ultima"]["aprovada"] and r["ultima"]["estado"] == estado and v not in lista and v not in outros)
        clientes, info_clientes = self._clientes_no_dia(i_meta)
        planilha: dict[int, dict] = {}
        for m in getattr(self.calc.metas, "planilha", self.calc.metas).dados():
            if m["mes"] == dia1:
                x = planilha.setdefault(m["id_vendedor"], {"fat": 0.0, "mus": 0.0, "out": 0.0, "cli": 0.0})
                for a, c in (("fat", "meta_fat"), ("mus", "meta_mus"), ("out", "meta_out"), ("cli", "meta_cli")):
                    x[a] += m[c]
        nomes = self.nomes()
        return {"regras": regras, "estado": estado, "i_meta": i_meta, "dia1": dia1, "data_ref": data_ref,
                "primeiro": primeiro, "ultimo": ultimo, "lista": lista, "outros": outros, "fora": fora,
                "sugestao": sugestao,
                "registros": registros, "clientes": clientes, "info_clientes": info_clientes, "planilha": planilha,
                "nome": lambda v: nomes.get(v) or f"Vendedor {v}"}

    def aprovacao(self, estado: str | None = None, mes: str | None = None) -> dict:
        """A aba Aprovação de metas: cada vendedor do estado com a sugestão (total, mussarela, produtos), os clientes
        do dia 1º, a meta da planilha e a aprovação em vigor (com quem aprovou e quem alterou)."""
        b = self._base_aprovacao(estado, mes)
        regras = b["regras"]
        sem_numero = b["info_clientes"]["fonte"] == "planilha"

        def linha(v: int, grupo: str) -> dict:
            s, r = b["sugestao"].get(v), b["registros"].get(v)
            ultima = r["ultima"] if r else None
            vigente = ultima if ultima and ultima["aprovada"] else None
            return {
                "id": v, "nome": b["nome"](v), "equipe": regras.grupo_vendedor(v), "grupo": grupo,
                "sugerida": ({"fat": round(s["fat"], 2), "mus": round(s["mus"], 2), "produtos": s["produtos"]}
                             if s else None),
                "clientes": b["clientes"].get(v, None if sem_numero else 0),
                "planilha": b["planilha"].get(v),
                "versao": ultima["id"] if ultima else None,
                "aprovada": None if vigente is None else {
                    **{c: vigente[c] for c in ("estado", "meta_fat", "meta_mus", "meta_out", "meta_cli", "sugerida_fat",
                                               "sugerida_mus", "clientes_carteira", "produtos")},
                    "clientes_dia": vigente["clientes_dia"].isoformat() if vigente["clientes_dia"] else None,
                    "aprovada_em": r["aprovada_em"], "aprovada_por": r["aprovada_por"],
                    "alterada_em": r["alterada_em"], "alterada_por": r["alterada_por"]},
                "retirada": ({"em": hora(ultima["salva_em"]), "por": ultima["salva_por_nome"]}
                             if ultima and not ultima["aprovada"] else None),
            }

        ordem = lambda x: (-((x["sugerida"] or {}).get("fat") or 0), x["nome"])  # noqa: E731
        i_meta, ib = b["i_meta"], b["i_meta"] - 1
        avisos = [a for a in (self.aprovadas.aviso,) if a]
        if b["data_ref"] < _fim(ib):
            avisos.append(f"O mês base ({rotulo_mes(ib)}) ainda não fechou: a sugestão usa só as vendas até "
                          f"{b['data_ref']:%d/%m/%Y}, e aprovar agora congela esse número.")
        return {
            "estado": b["estado"], "estados": list(ESTADOS), "data_ref": b["data_ref"].isoformat(),
            "mes": {"meta": texto_mes(i_meta), "base": texto_mes(ib), "rotulo_meta": rotulo_mes(i_meta),
                    "rotulo_base": rotulo_mes(ib), "curto_meta": curto_mes(i_meta),
                    "base_fechado": b["data_ref"] >= _fim(ib)},
            "opcoes_meses": [{"valor": texto_mes(i), "rotulo": rotulo_mes(i)}
                             for i in range(b["ultimo"], b["primeiro"] - 1, -1)],
            "clientes": b["info_clientes"],
            "vendedores": sorted((linha(v, "lista") for v in b["lista"]), key=ordem),
            "outros": sorted((linha(v, "outros") for v in b["outros"]), key=ordem),
            "fora": [linha(v, "fora") for v in b["fora"]],
            "avisos": avisos,
        }

    def aprovar(self, estado: str | None, mes: str | None, itens: list, autor: dict | None) -> dict:
        """Grava a aba: itens = [{id_vendedor, aprovada, meta_fat, meta_mus (ES), meta_cli, versao}], só os que
        mudaram. A aprovação nova tira o retrato da sugestão de agora (calculada aqui, não a do navegador); a edição
        de uma aprovada parte do retrato dela; aprovada falso retira. Devolve a aba de novo."""
        if not isinstance(itens, list) or not itens:
            raise ValueError("nenhuma meta para gravar")
        b = self._base_aprovacao(estado, mes)
        registros, vistos = [], set()
        for it in itens:
            if not isinstance(it, dict):
                raise ValueError("meta inválida")
            try:
                v = int(it.get("id_vendedor"))
            except (TypeError, ValueError):
                raise ValueError(f"vendedor inválido: {it.get('id_vendedor')!r}") from None
            if v in vistos:
                raise ValueError(f"o vendedor {v} veio duas vezes")
            vistos.add(v)
            nome = b["nome"](v)
            r = b["registros"].get(v)
            ultima = r["ultima"] if r else None
            vigente = ultima if ultima and ultima["aprovada"] else None
            versao = it.get("versao")
            if versao is not None and (isinstance(versao, bool) or not isinstance(versao, int)):
                raise ValueError(f"versão inválida na meta de {nome}")
            base = {"id_vendedor": v, "vendedor": nome, "versao": versao}
            if not it.get("aprovada"):
                if vigente:  # retirar: a linha nova repete a última, com aprovada falso
                    registros.append({**vigente, **base, "aprovada": False})
                continue
            if vigente:
                retrato = {c: vigente[c] for c in ("estado", "sugerida_fat", "sugerida_mus", "clientes_carteira",
                                                    "clientes_dia", "produtos")}
            elif v in b["sugestao"]:
                s, fonte = b["sugestao"][v], b["info_clientes"]["fonte"]
                retrato = {"estado": b["estado"], "sugerida_fat": round(s["fat"], 2), "sugerida_mus": round(s["mus"], 2),
                           "clientes_carteira": None if fonte == "planilha" else b["clientes"].get(v, 0),
                           "clientes_dia": (None if fonte == "planilha"
                                            else dt.date.fromisoformat(b["info_clientes"]["dia"])),
                           "produtos": s["produtos"]}
            else:
                raise ValueError(f"{nome} não está entre os vendedores do {b['estado']} em {curto_mes(b['i_meta'])}")
            es = retrato["estado"] == "ES"
            meta_fat = _reais(it.get("meta_fat"), f"a meta de {nome}")
            if meta_fat <= 0:
                raise ValueError(f"a meta de {nome} precisa ser maior que zero")
            meta_mus = _reais(it.get("meta_mus"), f"a mussarela de {nome}") if es else 0.0
            if meta_mus > meta_fat:
                raise ValueError(f"a mussarela de {nome} passa da meta total")
            meta_cli = _clientes(it.get("meta_cli"), nome)
            produtos, _ = distribuir(retrato["produtos"], meta_fat, meta_mus, es)
            registros.append({**retrato, **base, "aprovada": True, "meta_fat": meta_fat, "meta_mus": meta_mus,
                              "meta_out": round(meta_fat - meta_mus, 2) if es else 0.0, "meta_cli": meta_cli,
                              "produtos": produtos})
        if registros:
            self.aprovadas.gravar(b["dia1"], registros, autor)
        return self.aprovacao(b["estado"], texto_mes(b["i_meta"]))

    # --- ajustes de volume ------------------------------------------------------------------------
    def ajustar(self, estado: str | None, mes: str | None, itens: list, autor: dict | None) -> dict:
        """Grava os ajustes de volume da página (só administrador): itens = [{id_vendedor, id_area (BA; no ES, 0 ou
        vazio), id_produto, meta_volume (vazio = volta à sugerida pela conta, já dentro da faixa)}], cada um uma linha
        da sugestão de hoje. Quem tem a meta aprovada no mês ganha a diferença na aprovada (bi/ajustes.py). Devolve os
        vendedores com a aprovada alterada."""
        if self.ajustes is None:
            raise RuntimeError("os ajustes de volume precisam do banco de dados")
        if not isinstance(itens, list) or not itens:
            raise ValueError("nenhum ajuste para gravar")
        if len(itens) > MAX_AJUSTES:
            raise ValueError(f"no máximo {MAX_AJUSTES} ajustes de uma vez")
        self._conferir()
        regras = self.calc.regras()
        d = self._dados(regras)
        primeiro, ultimo = self.meses_possiveis()
        i_meta = ler_mes(mes) if mes else indice(self.calc.cache.data_ref())
        if not primeiro <= i_meta <= ultimo:
            raise ValueError(f"escolha um mês da meta entre {curto_mes(primeiro)} e {curto_mes(ultimo)}")
        estado = str(estado or "").upper()
        if estado not in ESTADOS:
            raise ValueError(f"estado inválido: {estado or 'vazio'}")
        es = estado == "ES"
        todos = set(self._vendedores(d, regras, estado, None, None, i_meta))
        pedidos, vistos = [], set()
        for it in itens:
            if not isinstance(it, dict):
                raise ValueError("ajuste inválido")
            try:
                v, p = int(it.get("id_vendedor")), int(it.get("id_produto"))
                a = 0 if es else int(it.get("id_area"))
            except (TypeError, ValueError):
                raise ValueError("ajuste sem vendedor, área ou produto válidos") from None
            if v not in todos:
                raise ValueError(f"o vendedor {v} não está entre os vendedores do {estado} em {curto_mes(i_meta)}")
            if (v, a, p) in vistos:
                raise ValueError(f"o produto {p} do vendedor {v} veio duas vezes")
            vistos.add((v, a, p))
            valor = it.get("meta_volume")
            if valor is None or valor == "":
                volume = None
            else:
                try:
                    volume = float(valor)
                except (TypeError, ValueError):
                    raise ValueError(f"a meta de volume do produto {p}: use um número") from None
                if not 0 <= volume <= MAX_VOLUME:  # também NaN
                    raise ValueError(f"a meta de volume do produto {p}: use um número a partir de zero")
                volume = round(volume, 4)
            pedidos.append((v, a, p, volume))
        linhas, _ = self._linhas(d, self._contexto(regras, estado), sorted({x[0] for x in pedidos}), None, i_meta)
        por_chave = {(ln["v"], 0 if es else ln["a"], ln["p"]): ln for ln in linhas}
        nomes = self.nomes()
        mudancas = []
        for v, a, p, volume in pedidos:
            ln = por_chave.get((v, a, p))
            nome_p = d["produtos"].get(p, (f"Produto {p}", ""))
            if ln is None:
                onde = "" if es else f" na área {d['nomes_areas'].get(a) or a}"
                raise ValueError(f"{nome_p[0]}{onde} não está na sugestão de {nomes.get(v) or f'Vendedor {v}'} em "
                                 f"{curto_mes(i_meta)} (sem venda no mês base ou área sem faturamento)")
            # "formula" para bi/ajustes.py é o que vale sem o ajuste: a conta dentro da faixa
            mudancas.append({"v": v, "a": a, "p": p, "volume": volume, "formula": ln["proposta"], "preco": ln["preco"],
                             "produto": nome_p[0], "unidade": nome_p[1] or "", "nome": nomes.get(v),
                             "grupo": "mussarela" if regras.grupo_produto(p) == "mussarela" else "outras"})
        alteradas = self.ajustes.gravar(dt.date(i_meta // 12, i_meta % 12 + 1, 1), mudancas, autor, self.aprovadas)
        return {"estado": estado, "mes": texto_mes(i_meta), "gravados": len(mudancas), "aprovadas": alteradas}


def _reais(valor, nome: str) -> float:
    try:
        x = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{nome}: use um valor em reais") from None
    if not 0 <= x <= 1e11:  # também NaN
        raise ValueError(f"{nome}: use um valor em reais a partir de zero")
    return round(x, 2)


def _clientes(valor, nome: str) -> int:
    if valor is None or valor == "":
        raise ValueError(f"preencha os clientes de {nome}")
    try:
        n = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"os clientes de {nome}: use um número inteiro") from None
    if not 0 <= n <= 100_000 or n != int(n):
        raise ValueError(f"os clientes de {nome}: use um número inteiro a partir de zero")
    return int(n)
