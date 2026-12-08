"""Página Gestão ("Gestão da equipe"): campanhas por vendedor, objetivos da região e histórico interno de cada vendedor.

Campanha: o que o administrador lança para um ou mais vendedores de uma região (ES ou BA; o Edir é da BA). Em cada
campanha ele escolhe o indicador (positivação, mix médio, efetividade, frequência, preço médio por produto ou uma
Personalizada montada por blocos; a conta de cada um está no texto dos indicadores, bi/indicadores.py), o prazo (de 1 a
26 semanas, ou até uma data; no máximo 182 dias), o período da base, a meta e, se quiser, a premiação. Numa campanha
não existe a forma "crescimento": crescer X% é a meta Percentual. A situação sai das datas, pelo dia de hoje:
Planejada (antes do início), Em vigor (do início ao fim) e Encerrada (depois do fim, ou quando o administrador encerra
antes). No quadro da região a campanha Encerrada continua por 30 dias depois do fim (número fixo no código; a que
ainda não tem o resultado congelado fica até congelar). A etiqueta no quadrado do vendedor só existe enquanto a
campanha está Em vigor.

Base de cada vendedor: o mesmo indicador da campanha, medido num período fechado que o administrador escolhe em cada
campanha: semana, quinzena, mês, trimestre, semestre ou ano (sem escolha, mês). Vale o último período que termina antes
do início da campanha: semana de segunda a domingo; quinzena de 1 a 15 ou de 16 ao fim do mês; trimestre e semestre do
ano civil (indicadores.janela_fechada). A base usa o período todo, sem ajustar ao tamanho da campanha: uma campanha de
2 semanas com base "mês" compara as 2 semanas com o mês todo. Nas campanhas de antes da migração 012 (sem período da
base), a base é um período com o mesmo número de dias da campanha, logo antes do início (indicadores.janela_base). Na
base, "cliente novo", "recuperado" e "nunca ou já comprava os produtos" contam a partir do começo do período da base, e
não do início da campanha.

Quando a base é medida e refeita: a base é medida quando os dados chegam ao último dia do período dela e fica gravada.
Até lá aparece "aguardando os dados" e a meta Percentual ainda não existe. Ela só é medida de novo, para todos os
vendedores, quando muda o período dela (o início da campanha ou o período da base escolhido; nas campanhas de antes da
012, também o fim, ao editar, encerrar antes ou prorrogar) ou o que a campanha mede (o indicador, quem conta, os
filtros, os produtos e, no preço médio, também o preço-alvo de um produto). O vendedor que entra depois ganha a base
do mesmo período. Fora isso a base não muda: se depois mudarem os dias de atendimento das áreas, as regras das metas
ou os dados daquele período, o resultado em curso usa o de agora e a base fica como foi gravada.

Meta de cada vendedor (Número, Percentual, meta própria): o tipo é um só para a campanha (sem escolha, Número).
- Número: o valor que cada vendedor precisa atingir (nos indicadores em %, 80 quer dizer 80%).
- Percentual: a base de cada um + X%, multiplicando: base 200 + 10% = 220; base 62% + 10% = 68,2% (não 72%).
- "Base + N" (quanto a mais sobre a base; nos indicadores em %, N em pontos): só nas campanhas antigas que já usavam
  esse tipo; não se cria mais.
- Meta própria: o administrador pode dar a um vendedor um valor diferente do padrão da campanha (outro número ou outro
  percentual, no mesmo tipo). Sem ela, vale a meta padrão.
- Meta em clientes ou em produtos que sai de uma conta sobre a base (Percentual ou "base + N") arredonda para cima:
  base 23 clientes + 10% = 25,3; a meta é 26.
- No preço médio a meta é sempre o preço-alvo de cada produto; no objetivo da equipe, sempre Número.

Quando o vendedor fica sem meta: na meta Percentual (e na "base + N"), enquanto a base dele não foi medida; na
Percentual, também quando a base dele é zero ou não tem valor (uma média sem cliente no período, por exemplo); em
qualquer tipo, quando a meta própria dele é zero. Sem meta, o vendedor fica sem % da meta, com a etiqueta sem cor e sem
número, fora do % da campanha (a barra avisa "N de M com meta"), sem prêmio e com a situação "Sem meta". No preço
médio a meta existe sempre, mas o % só sai para quem tem, em pelo menos um produto da campanha, venda no período da
base e venda agora.

Resultado e parciais: enquanto a campanha está Em vigor, o resultado de cada vendedor é calculado na hora, do início da
campanha até o último dia com dados (o "dados até" da página: o último dia com venda nos dados recebidos). As parciais
são o valor acumulado desde o início até o fim de cada bloco de 7 dias contados do início (semana 1 = os 7 primeiros
dias; semana 2 = os 14 primeiros), e não o valor da semana sozinha: 12 clientes na semana 1 e 20 na semana 2 quer
dizer 20 desde o início. A parcial aparece quando os dados chegam ao último dia do bloco. A última semana não tem
parcial: é o resultado. No preço médio, o resultado e as parciais são o % da meta.

Congelamento do resultado: passada a data do fim, enquanto os dados não passam dela, o resultado é "provisório": vai
do início até o último dia com dados e ainda pode mudar. Quando os dados chegam ao dia seguinte ao fim (folga de 1
dia, fixa no código), o resultado e as parciais de cada vendedor são gravados e não mudam mais: é o resultado
congelado. A gravação acontece na primeira vez que alguém abre o quadro, o detalhe da campanha ou o histórico de um
vendedor depois disso, com os dados daquele momento. Campanha arquivada não congela enquanto está arquivada. O
objetivo da equipe nunca congela.

Encerrar, prorrogar e arquivar: só o administrador.
- Encerrar (antes de congelar, e só depois que a campanha tem dados): o fim passa a ser o último dia com dados, se ele
  vier antes do fim marcado, e o resultado congela na hora, sem a folga de 1 dia.
- Prorrogar: empurra o fim. O botão "Prorrogar 2 semanas" dá 14 dias; a conta aceita de 1 a 182 dias, sem passar dos
  182 dias de campanha. O resultado e as parciais congelados são apagados, a conta volta a correr desde o início e
  congela de novo no fim novo.
- Nos dois, a base continua a mesma; nas campanhas de antes da 012 ela é medida de novo, no tamanho novo.
- Arquivar: tira a campanha do quadro e da lista do Assistente; o histórico dos vendedores continua. Excluir apaga a
  campanha e os registros dela no histórico (as observações ficam).
- Com o resultado congelado, só mudam o nome, a etiqueta, a descrição e a premiação (o prazo, só pelo Prorrogar).

Classes do resultado (meta batida, melhorou, não passou da base): comparam o resultado com a meta e com a base.
- "Meta batida": resultado igual ou acima da meta. Há uma folga fixa no código: a partir de 99,95% da meta já conta.
- "Melhorou sobre a base": não bateu a meta, mas ficou acima da base. A página mostra quanto do caminho foi feito:
  (resultado − base) ÷ (meta − base).
- "Abaixo da base": não bateu a meta e ficou igual ou abaixo da base. Entra aqui também quem não tem base para
  comparar e não bateu a meta.
- "Sem meta para comparar": sem base e sem meta. "Sem dados": sem resultado (uma média sem cliente ou sem visita).
- "Sobre a base" é a diferença resultado − base (em %, essa diferença ÷ a base).
A página mostra a classe quando a campanha está Encerrada. O servidor calcula a classe também com a campanha correndo
(é o que o Assistente recebe): aí, nos indicadores de total (positivação em clientes, faturamento, volume, produtos), o
resultado parcial é comparado com a base do período todo, e "Abaixo da base" no começo da campanha é o esperado.

% da meta e % da campanha (a barra): o % da meta de cada vendedor é o resultado dele ÷ a meta dele (no preço médio, é
o próprio resultado). O % da campanha, na barra do cartão, junta os vendedores que têm resultado e meta:
- indicadores de total (positivação em clientes, faturamento, volume, produtos distintos): a soma dos resultados ÷ a
  soma das metas;
- indicadores de média (mix médio, efetividade, frequência, por cliente, positivação em % da base): a média simples
  do % da meta de cada vendedor;
- preço médio: os aumentos de preço feitos ÷ os pedidos, somados em R$ entre os vendedores.
Em vigor, usa o resultado até agora; Encerrada, o resultado final (ou o provisório); Planejada, não tem. Não é a mesma
conta do total do detalhe (a linha "Equipe"; o "total" que o Assistente recebe), calculado enquanto o resultado não
está congelado: esse é a soma dos vendedores nos indicadores de total (o cliente atendido por dois vendedores conta
duas vezes; o número sem repetir vem à parte) e, nos de média, o indicador calculado com os vendedores juntos (no
preço médio, a mesma conta da barra).

O que muda de pessoa para pessoa: cada pessoa vê só os vendedores do acesso dela, e as contas que juntam vendedores
usam só esses. Por isso o % da campanha, o "N de M na meta", o número de premiados, o total de prêmios em R$ e o total
do detalhe podem ser diferentes para duas pessoas na mesma campanha (o detalhe avisa quantos vendedores ficaram fora do
acesso). No objetivo da equipe, quem vê só parte da equipe recebe o indicador só dos vendedores dela, contra a meta da
equipe toda; a página avisa "conta só os seus N de M vendedores".

Situação pelo ritmo: é calculada vendedor a vendedor, contra a meta dele, enquanto o resultado não está congelado (a
página mostra com a campanha Em vigor). O ritmo esperado é a parte dos dias úteis da campanha que já passou até o
último dia com dados (esse dia conta inteiro), pelo calendário da região do vendedor. Os limites são fixos no código.
- Indicadores de total, frequência e positivação em % da base: "Meta batida" com 100% da meta ou mais (aqui sem a
  folga dos 99,95%); "No ritmo" quando o % da meta é igual ou maior que o ritmo esperado; "Atenção" a partir de 90% do
  esperado; "Abaixo do ritmo" abaixo disso. Com os dados já no fim da campanha, o esperado é 100%.
- Indicadores de média (mix médio, efetividade, preço médio, por cliente): não usam o ritmo. Com 99,95% da meta ou
  mais, "Na meta" (e "Meta batida" quando os dados chegam ao fim); de 90% para cima, "Atenção"; abaixo, "Abaixo da
  meta".
- Só os indicadores de total têm projeção: resultado ÷ dias úteis que passaram × dias úteis da campanha.
- "Sem meta": vendedor sem meta. "Sem dados": média sem cliente ou sem visita.

Cores: a cor da etiqueta do vendedor, da barra da campanha e da coluna "% da meta" sai só do % da meta, num degradê
(web/js/indicadores.js corMeta): vermelho até 50%, amarelo em 80%, verde em 100% e um verde mais forte até 150%. Ela
não considera o ritmo: no começo de uma campanha de total, o vermelho é o esperado. A classe do resultado usa três
cores: verde ("Meta batida"), amarelo ("Melhorou sobre a base") e vermelho ("Abaixo da base"); a coluna "Evolução" da
grade do preço médio usa as mesmas três.

Preço médio: a meta é o preço-alvo de cada produto da campanha (até 30 produtos). O % da meta é o aumento de preço
feito ÷ o aumento pedido, do preço de cada produto na base do vendedor até o preço-alvo, somados em R$ nas quantidades
vendidas agora (a conta completa está no texto dos indicadores: indicadores.progresso_preco). A base guarda o preço de
cada produto (base_precos, migração 013). A meta própria de um vendedor é o preço-alvo dele nos produtos em que é
diferente do da campanha (alvos_precos, migração 015). Classes: verde = chegou ao preço-alvo (% da meta de 99,95% ou
mais); amarelo = subiu sem chegar; vermelho = não subiu ou caiu. Para quem já estava no alvo na base a meta é manter:
abaixo de 100% é vermelho. Na grade, o "Ganho/perda" de um produto é (preço de agora − preço da base) × a quantidade
vendida na campanha, e conta também o produto que já estava no alvo. A linha "Equipe" junta os vendedores da tabela:
os preços pesam pela quantidade de cada um e o % soma os aumentos em R$, como a barra.

Cobertura da carteira: na positivação que conta todos os clientes, a base e o resultado guardam também a cobertura (o
"% da base"): os clientes que o vendedor atendeu ÷ os clientes ativos da carteira dele no início (a conta e de onde
vem a lista de ativos estão no texto dos indicadores, indicadores._cobertura, e em bi/carteira.py). A meta da
positivação pode ser em clientes ou em % da base; em % da base, o valor do indicador é a própria cobertura. Na campanha
vale sempre a lista de ativos do início dela; na base de mais de 31 dias (trimestre, semestre, ano), cada mês usa os
ativos do seu 1º dia. Enquanto o histórico da carteira não chega nos dados, a positivação em % da base fica
aguardando, com aviso. A "Cobertura da carteira" de antes (% da carteira de hoje) só existe nas campanhas antigas.

Premiação: opcional, só nas campanhas. Um prêmio único (uma faixa) ou por faixas (até 10), as mesmas para todos os
vendedores. Cada faixa tem um % (de 1 a 500, com uma casa decimal) e um prêmio em texto, em R$ ou os dois. Cada
vendedor ganha a maior faixa que atingir; as faixas não se somam. O % que decide a faixa é escolhido na campanha:
- sobre o número atingido: resultado ÷ meta (o padrão na meta Número);
- sobre o crescimento: (resultado − base) ÷ (meta − base). O administrador pode escolher na meta Número; na meta
  Percentual (e na "base + N") e no preço médio é sempre este (no preço médio, é o próprio % da meta).
Casos especiais no crescimento: quem já estava na meta na base (base igual ou acima da meta) ou não tem base usa
resultado ÷ meta; com a base ainda aguardando os dados, não há %; abaixo da base o % fica negativo ("abaixo da
base"). A faixa tem uma folga fixa de arredondamento: 79,96% conta como 80%.

Prêmio previsto, final e guardado: enquanto a campanha corre (ou o resultado é provisório), o prêmio de cada um é só o
previsto com o resultado até agora; nos indicadores de total o detalhe mostra também a faixa "no ritmo", com a
projeção. Vira o final quando o resultado congela. Nesse momento, o prêmio de cada vendedor e as faixas que valiam
ficam guardados no registro "Resultado" do histórico dele. O detalhe e o quadro não usam esse registro: recalculam
sempre com o resultado congelado e as faixas atuais. Se a premiação for mudada depois do resultado, o histórico ganha
uma linha de alteração com o prêmio novo de cada um, e o registro "Resultado" antigo continua com o prêmio da época.
O número de premiados conta quem ganhou alguma faixa, e o total em R$ soma os valores (só existe se alguma faixa tem
valor em R$); os dois contam só os vendedores do acesso de quem vê.

Objetivo da equipe: um indicador da equipe da região num período (até 366 dias), contra uma meta Número da equipe. É o
total da equipe, sem repetir clientes entre os vendedores (indicadores.total_equipe), do início até o último dia com
dados; é calculado sempre na hora e nunca congela. Aceita também a forma crescimento (contra o período anterior ou o
mesmo período do ano anterior) e não tem premiação; no preço médio é um índice contra os preços-alvo (100% = no alvo;
veja o texto dos indicadores). A equipe são os vendedores da região com meta em algum dos meses do objetivo (as metas
da página Metas: a planilha, com as aprovadas no painel por cima); se ninguém tem meta nesses meses, vale a equipe do
mês das metas e, sem ela, quem vendeu nos últimos 12 meses e não está inativo no ERP. A situação usa o ritmo dos dias
úteis da região, com os mesmos limites das campanhas. O objetivo fica no topo da página até 7 dias depois do fim
(número fixo no código).

Histórico do vendedor: as observações do administrador e o que aconteceu em cada campanha dele: "Campanha lançada"
(com a base e a meta dele), alterada, prorrogada, encerrada, saiu da campanha, a parcial de cada semana e o resultado.
Cada registro guarda o retrato daquele momento (a base, a meta, as faixas da premiação). Com a campanha Em vigor
entram só as parciais, calculadas na hora (cada uma no dia seguinte ao fim da semana dela). O resultado só aparece
depois da data do fim: primeiro o provisório, calculado na hora, e depois o congelado, no dia seguinte ao fim.

Meta de venda do dia: é a expectativa diária do painel de desempenho, que a página Metas mostra no lugar do
"necessário por dia útil" (a conta está no texto de bi/desempenho.py, em "Expectativa diária"). Aqui só se escolhe o
dia: o primeiro dia útil da região do vendedor contando de hoje, dentro do mês de hoje. Só existe quando o mês de
hoje está entre os meses escolhidos na página, e para vendedor do ES ou da BA com meta no mês; passado o último dia
útil do mês, não há meta do dia. O painel de desempenho da própria Gestão (abaixo da equipe) também é calculado em
bi/desempenho.py.

Quem vê e quem mexe: só o administrador lança, muda, encerra, prorroga, arquiva e exclui campanhas, cria objetivos e
escreve observações. Quem tem a página acompanha: vê as campanhas em que há pelo menos um vendedor do acesso dela (só
as linhas desses vendedores), os objetivos das regiões em que tem vendedor e o histórico dos vendedores do acesso. O
acesso de cada pessoa (todos os vendedores, só as equipes ou só alguns) é escolhido na tela Usuários e vale para
todas as páginas. Em Gestão › Configurar ficam os dias de atendimento e o dia de faturamento das áreas. O quadro de
uma região tem um quadrado por vendedor do acesso: a equipe do mês das metas e quem está numa campanha Planejada ou
Em vigor.

Dias de atendimento das áreas: servem para a efetividade (como entram na conta está no texto dos indicadores). Ficam
na tabela areas_atendimento, que o administrador ajusta em Gestão › Configurar: os dias da semana de cada área
comercial, a área marcada como não atendida ou a área ainda pendente. O nome da área só sugere os dias ("TEIXEIRA
(SEXTA)" = sexta); quem decide é o administrador. Sem os pedidos de venda ou sem a frequência de compra dos clientes
nos dados, a efetividade espera, com aviso.

Dia de faturamento das áreas: fica ao lado dos dias de atendimento, em Gestão › Configurar (tabela
areas_faturamento): os dias da semana em que a área fatura (de segunda a sábado) e, na área quinzenal, uma data em
que ela faturou (dali em diante conta de 14 em 14 dias). Não entra nas contas da Gestão: é de onde a página Metas
tira o ritmo dos vendedores da Bahia (está explicado no texto das Metas). A tela sugere o dia pelas notas das
últimas 13 semanas da área: os dias da semana com 25% do valor faturado ou mais (sem nenhum, o de maior valor);
quem decide é o administrador. Área sem dia de faturamento segue pelos dias úteis no ritmo.

Arredondamentos: os valores saem do servidor com 2 casas quando são 100 ou mais e com 4 casas abaixo disso (os
percentuais vão em fração: 0,8123 = 81,23%). A página mostra o % da meta sem casas decimais: 99,6% aparece como
"100%", mas só é "Meta batida", e só ganha a faixa de 100%, a partir de 99,95%. A meta em clientes ou em produtos que
sai de uma conta sobre a base arredonda para cima.

Assistente: usa as mesmas funções (ContextoGestao). A lista traz até 30 campanhas e objetivos que a pessoa vê, sem os
arquivados. O andamento de uma campanha são as linhas do detalhe (base, meta, resultado, % da meta, classe, situação e
prêmio de cada vendedor) e o total; não traz o % da campanha (a barra) nem as parciais. O rascunho (propor_acao)
confere a campanha e mede a base de cada vendedor sem gravar: quem lança é o administrador, no botão.

Notas técnicas: tudo fica no PostgreSQL (migrações 007, 008, 009, 012, 013, 015, 016, 033 e 051; o histórico, na tabela
gestao_eventos). As contas usam o recorte com todos os vendedores do Assistente, filtrando os vendedores no SQL, e
ficam guardadas no próprio recorte (refeito quando os dados, as regras ou as metas mudam). Base pendente e resultado
vencido são gravados na leitura seguinte (cálculo preguiçoso), com a coluna versao evitando gravar por cima de uma
mudança feita no meio.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import math
import re
from collections import defaultdict
from types import SimpleNamespace

from . import faturamentos
from .banco import BancoForaDoAr, hora
from .calendario import Calendario
from .configuracao import Regras
from .conversas import NaoEncontrada, id_valido, novo_id
from .desempenho import (FAIXAS as FAIXAS_DESEMPENHO, MESES_EVOLUCAO, PERIODOS as PERIODOS_DESEMPENHO, SEGMENTOS,
                         TROCA as TROCA_DESEMPENHO, Painel, periodo as periodo_desempenho)
from .indicadores import (ABERTURAS, BASES, BASES_COM_PRODUTO, COMBINACOES, COMPARAR, FILTROS, FILTROS_PRODUTO,
                          FORMAS, MAX_PRODUTOS_PRECO, MEDIDAS, META_EM, PERIODOS_BASE, TIPOS, _marcas, _redondo, alvos_do_vendedor,
                          calcular, calendario_periodo, da_base, descritor, filtros_aceitos, janela_base, janela_fechada, medir,
                          normalizar, periodo_base, precos_de, progresso_preco, progresso_preco_juntos, total_equipe,
                          unidades, valor_de)
from .metas import MESES
from .projecoes import NOME_EQUIPE

__all__ = ["Gestao", "ContextoGestao", "SemDados", "andamento", "calendario_periodo", "unidades", "validar",
           "situacao", "prazo", "alvo_de", "classe_resultado", "comparar", "classe_preco", "comparar_preco",
           "andamento_preco", "ganho_preco", "produtos_preco", "equipe_preco", "valor_vendedor", "rotulo_padrao", "texto_alvo", "publica", "pct_premiacao", "premio_de",
           "texto_premiacao"]

TIPOS_ITEM = {"acao": "campanha", "objetivo": "objetivo"}
REGIOES = ("ES", "BA")
EQUIPES_REGIAO = {"ES": ("ES",), "BA": ("BA", "EDIR")}  # o Edir segue o calendário da BA
EQUIPES = ("ES", "BA", "EDIR")
ALVOS = {"fixo": "o número a atingir", "pct": "a base + X%",
         "mais": "a base + N (só nas campanhas de antes)"}  # na tela: Número e Percentual
ANTIGA = "logo_antes"
ANTIGAS = ("pct_carteira",)  # formas só das campanhas de antes: a cobertura da carteira virou a positivação em % da base  # base_periodo das campanhas de antes da 012 (o mesmo tamanho, logo antes do início)
SITUACOES = {"planejada": "Planejada", "em_vigor": "Em vigor", "encerrada": "Encerrada"}
GRUPOS = ("mussarela", "outras")
MAX_NOME = 120
MAX_TEXTO = 2000
MAX_ROTULO = 20
MAX_DIAS = 366  # objetivo
MAX_DIAS_ACAO = 182  # 26 semanas
MAX_SEMANAS = 26
MAX_MEMO = 500
MAX_PREVIA = 300  # vendedores na prévia da base
FOLGA_CONGELAR = 1  # o resultado congela quando os dados passam um dia do fim (pega as notas do dia seguinte)
DIAS_ENCERRADAS = 30  # a campanha encerrada fica no quadro e nas etiquetas por mais 30 dias
DIAS_OBJETIVO = 7  # o objetivo que terminou fica no topo por mais uma semana
PRORROGAR = 14
MAX_FAIXAS = 10  # faixas da premiação
MAX_PCT_FAIXA = 500
MAX_PREMIO = 120  # a descrição do prêmio
MAX_VALOR_PREMIO = 10_000_000
SOBRE = {"resultado": "o número atingido (resultado ÷ meta)",
         "crescimento": "o crescimento sobre a base ((resultado − base) ÷ (meta − base))"}  # o % que decide a faixa
TRAVA_ACOES = 7_240_103  # pg_advisory_xact_lock: o mesmo rascunho do Assistente lançado duas vezes vira uma campanha só
DIAS_SEMANA = {"SEGUNDA": 1, "TERCA": 2, "QUARTA": 3, "QUINTA": 4, "SEXTA": 5, "SABADO": 6, "DOMINGO": 7}
ROTULOS = {"positivacao": "Positivação", "mix_medio": "Mix", "efetividade": "Efetividade", "frequencia": "Frequência",
           "preco_medio": "Preço"}
ROTULOS_MEDIDA = {("faturamento", "total"): "Faturamento", ("faturamento", "por_cliente"): "Venda média",
                  ("volume", "total"): "Volume", ("volume", "por_cliente"): "Volume/cliente",
                  ("clientes", "pct_carteira"): "Carteira", ("produtos", "total"): "Produtos"}
ORDEM_EVENTO = {"lancada": 0, "nota": 1, "parcial": 2, "editada": 3, "prorrogada": 3, "encerrada": 3, "removido": 3,
                "resultado": 4}
_COLUNAS = ("id", "tipo", "nome", "rotulo", "descricao", "regiao", "status", "inicio", "fim", "metrica", "parametros",
            "filtros", "alvo_tipo", "meta_padrao", "base_periodo", "base_inicio", "base_fim", "premiacoes", "arquivada",
            "rascunho", "encerrada_em",
            "encerrada_por_nome", "resultado_em", "versao", "criada_em", "criada_por", "criada_por_nome",
            "atualizada_em", "atualizada_por_nome")
_CAMPOS = ", ".join(f"c.{x}" for x in _COLUNAS)
_COLUNAS_V = ("id_vendedor", "meta", "base", "base_num", "base_den", "base_em", "resultado", "resultado_num",
              "resultado_den", "parciais", "entrou_em", "base_precos", "resultado_precos", "alvos_precos",
              "base_cobertura", "resultado_cobertura")
_FALTA = object()  # _Contas.memo: a conta ainda não guardada (None é um valor que pode ser guardado)


class SemDados(RuntimeError):
    """Os dados de vendas ainda não estão prontos (o servidor responde 503)."""


def _data(texto, campo: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(texto or "")[:10])
    except ValueError:
        raise ValueError(f"a data de {campo} deve ser AAAA-MM-DD (veio {texto!r})") from None


def _numero(valor, campo: str) -> float:
    try:
        n = float(valor or 0)
    except (TypeError, ValueError):
        raise ValueError(f"{campo} deve ser um número (veio {valor!r})") from None
    if n != n or n < 0 or n > 1e12:
        raise ValueError(f"{campo} deve ser um número de 0 para cima")
    return n


def _texto(valor, campo: str, maximo: int = MAX_TEXTO) -> str:
    t = str(valor or "").strip()
    if len(t) > maximo:
        raise ValueError(f"{campo} pode ter até {maximo} caracteres")
    return t


def _dm(d: dt.date) -> str:
    return f"{d:%d/%m}"


def _float(x):
    return None if x is None else float(x)


# --- conferência ------------------------------------------------------------------------------
def _canonicos(cur, sql: str, valores: list[str], erro: str) -> list[str]:
    """Os valores como estão nos dados (sem diferenciar maiúsculas e acentos); levanta ValueError se algum não existe."""
    existentes = {}
    for (v,) in cur.execute(sql).fetchall():
        if v:
            existentes.setdefault(_chave(v), v)
    saida, faltam = [], []
    for v in valores:
        achado = existentes.get(_chave(v))
        (saida if achado else faltam).append(achado or v)
    if faltam:
        raise ValueError(f"{erro} nos dados: {', '.join(faltam)}")
    return list(dict.fromkeys(saida))


def _chave(texto) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(t.lower().split())


def _lista(valor, campo: str) -> list:
    if valor in (None, ""):
        return []
    if not isinstance(valor, (list, tuple)):
        raise ValueError(f"{campo} deve ser uma lista")
    return [v for v in valor if v not in (None, "")]


def _produtos_validos(cur, regras: Regras, brutos: list) -> list[int]:
    """Códigos de produto como as vendas os têm (o equivalente), sem repetir; levanta ValueError se algum não existe
    ou está marcado como "não conta"."""
    produtos = []
    for p in brutos:
        try:
            produtos.append(regras.produto(int(p)))  # as vendas já vêm com o produto equivalente
        except (TypeError, ValueError):
            raise ValueError(f"código de produto inválido: {p!r}") from None
    produtos = list(dict.fromkeys(produtos))
    if not produtos:
        return []
    achados = dict(cur.execute(f"SELECT id_produto, grupo FROM produtos WHERE id_produto IN ({_marcas(produtos)})",
                               produtos).fetchall())
    faltam = [str(p) for p in produtos if p not in achados]
    if faltam:
        raise ValueError(f"produto não encontrado: {', '.join(faltam)}")
    fora = [str(p) for p in produtos if achados[p] == "fora"]
    if fora:
        raise ValueError(f"produto marcado como \"não conta\" nas regras das metas: {', '.join(fora)}")
    return produtos


def _filtros(bruto: dict, cur, regras: Regras) -> dict:
    """Confere os filtros e devolve só os preenchidos, com os valores como estão nos dados."""
    if not isinstance(bruto, dict):
        raise ValueError("filtros inválidos")
    desconhecidos = set(bruto) - set(FILTROS)
    if desconhecidos:
        raise ValueError(f"filtro desconhecido: {', '.join(sorted(desconhecidos))}")
    saida = {}
    produtos = _produtos_validos(cur, regras, _lista(bruto.get("produtos"), "produtos"))
    if produtos:
        saida["produtos"] = produtos
    grupos = [str(g).strip().lower() for g in _lista(bruto.get("grupos"), "grupos")]
    if any(g not in GRUPOS for g in grupos):
        raise ValueError("grupo deve ser mussarela ou outras")
    if grupos:
        saida["grupos"] = list(dict.fromkeys(grupos))
    textos = {
        "linhas": ("SELECT DISTINCT linha FROM produtos", "linha não encontrada"),
        "ufs": ("SELECT DISTINCT uf FROM clientes", "UF não encontrada"),
        "segmentos": ("SELECT DISTINCT segmento FROM clientes", "segmento não encontrado"),
        "areas": ("SELECT DISTINCT area FROM clientes", "área comercial não encontrada"),
    }
    for chave, (sql, erro) in textos.items():
        valores = [str(v).strip() for v in _lista(bruto.get(chave), chave)]
        if valores:
            saida[chave] = _canonicos(cur, sql, valores, erro)
    categorias = [str(c).strip() for c in _lista(bruto.get("categorias"), "categorias")]
    if categorias:
        conhecidas = {_chave(c): c for c in regras.categorias}
        faltam = [c for c in categorias if _chave(c) not in conhecidas]
        if faltam:
            raise ValueError(f"categoria não existe nas regras das metas: {', '.join(faltam)} "
                             f"(as categorias são: {', '.join(regras.categorias) or 'nenhuma'})")
        saida["categorias"] = list(dict.fromkeys(conhecidas[_chave(c)] for c in categorias))
    return saida


def _metas_produto(bruto, cur, regras: Regras, sem_alvo: bool = False) -> list[dict]:
    """Preço médio: [{id, meta}] com o código equivalente, sem repetir (o último preço vale). sem_alvo: a prévia da
    base, que mede o preço de cada produto antes de o preço-alvo ser digitado (meta None)."""
    itens = _lista(bruto, "metas_produto")
    if not itens:
        raise ValueError("no preço médio, escolha os produtos e o preço-alvo de cada um (metas_produto)")
    if len(itens) > MAX_PRODUTOS_PRECO:
        raise ValueError(f"o preço médio acompanha até {MAX_PRODUTOS_PRECO} produtos")
    alvos = {}
    for i in itens:
        if not isinstance(i, dict) or i.get("id") in (None, ""):
            raise ValueError("metas_produto: use uma lista de {id, meta}")
        pid, = _produtos_validos(cur, regras, [i["id"]])
        if sem_alvo and i.get("meta") in (None, ""):
            alvos[pid] = None
            continue
        meta = _numero(i.get("meta"), f"o preço-alvo do produto {i['id']}")
        if not meta and not sem_alvo:
            raise ValueError(f"dê o preço-alvo do produto {i['id']} (R$ por unidade)")
        alvos[pid] = meta or None
    return [{"id": p, "meta": m} for p, m in alvos.items()]


def _alvos_proprios(bruto, metas_produto: list[dict], regras: Regras, vid: int) -> dict | None:
    """Preço médio: a meta própria do vendedor, o preço-alvo dele em cada produto ({"<produto>": R$}), só nos produtos
    em que é diferente do da campanha; None = os da campanha."""
    if bruto in (None, "", {}):
        return None
    if not isinstance(bruto, dict):
        raise ValueError(f"a meta própria do vendedor {vid} no preço médio: use {{código do produto: preço-alvo}}")
    campanha = {p["id"]: p["meta"] for p in metas_produto}
    saida = {}
    for chave, preco in bruto.items():
        if preco in (None, ""):
            continue
        try:
            pid = regras.produto(int(chave))
        except (TypeError, ValueError):
            raise ValueError(f"código de produto inválido na meta própria do vendedor {vid}: {chave!r}") from None
        if pid not in campanha:
            raise ValueError(f"a meta própria do vendedor {vid} tem o produto {pid}, que não está na campanha")
        preco = _numero(preco, f"o preço-alvo próprio do vendedor {vid} no produto {pid}")
        if not preco:
            raise ValueError(f"o preço-alvo próprio do vendedor {vid} no produto {pid} precisa ser maior que zero")
        if preco != campanha[pid]:
            saida[str(pid)] = preco
    return saida or None


def _premiacoes(bruto, alvo_tipo: str, metrica: str) -> dict | None:
    """A premiação da campanha: {sobre, faixas: [{pct, premio, valor}]}, as faixas em ordem crescente de pct (em %);
    valor em R$ (None = só a descrição). sobre: o % que decide a faixa (SOBRE); na meta Percentual (e na base + N das
    de antes) e no preço médio, sempre o crescimento. None = sem premiação."""
    if bruto in (None, "", {}, []):
        return None
    if not isinstance(bruto, dict):
        raise ValueError("premiacoes: use {sobre, faixas: [{pct, premio, valor}]}")
    faixas = _lista(bruto.get("faixas"), "as faixas da premiação")
    if not faixas:
        return None
    if len(faixas) > MAX_FAIXAS:
        raise ValueError(f"a premiação pode ter até {MAX_FAIXAS} faixas")
    saida = {}
    for f in faixas:
        if not isinstance(f, dict):
            raise ValueError("cada faixa da premiação: {pct, premio, valor}")
        pct = round(_numero(f.get("pct"), "o % da faixa"), 1)
        if not 1 <= pct <= MAX_PCT_FAIXA:
            raise ValueError(f"o % de cada faixa da premiação vai de 1 a {MAX_PCT_FAIXA} (% da meta)")
        pct = int(pct) if pct == int(pct) else pct
        texto = _num(pct, {"formato": "pct"})
        if pct in saida:
            raise ValueError(f"a faixa de {texto}% aparece duas vezes na premiação")
        premio = " ".join(str(f.get("premio") or "").split())
        if len(premio) > MAX_PREMIO:
            raise ValueError(f"o prêmio de cada faixa pode ter até {MAX_PREMIO} caracteres")
        valor = None
        if f.get("valor") not in (None, ""):
            valor = round(_numero(f["valor"], f"o valor do prêmio da faixa de {texto}%"), 2)
            if valor > MAX_VALOR_PREMIO:
                raise ValueError(f"o valor do prêmio da faixa de {texto}% passa de R$ 10 milhões")
        if not premio and not valor:
            raise ValueError(f"dê o prêmio da faixa de {texto}% (a descrição ou o valor em R$)")
        saida[pct] = {"pct": pct, "premio": premio, "valor": valor}
    sobre = str(bruto.get("sobre") or "resultado").strip().lower()
    if sobre not in SOBRE:
        raise ValueError("a premiação é sobre o crescimento (crescimento) ou sobre o número atingido (resultado)")
    if alvo_tipo != "fixo" or metrica == "preco_medio":
        sobre = "crescimento"
    return {"sobre": sobre, "faixas": [saida[p] for p in sorted(saida)]}


def regiao_do_grupo(grupo: str) -> str | None:
    """ES ou BA para a equipe do vendedor (o Edir é da BA); None para quem não é de nenhuma (oculto)."""
    return next((r for r, equipes in EQUIPES_REGIAO.items() if grupo in equipes), None)


def rotulo_padrao(metrica: str, p: dict) -> str:
    """O nome curto da etiqueta do vendedor ("Mix", "Positivação"; a positivação em % da base, "Cobertura")."""
    if metrica == "positivacao" and p.get("meta_em") == "pct_base":
        return "Cobertura"
    if metrica != "personalizada":
        return ROTULOS[metrica]
    return ROTULOS_MEDIDA.get((p.get("medida"), p.get("forma")), "Crescimento" if p.get("forma") == "crescimento"
                              else MEDIDAS.get(p.get("medida"), "Campanha"))


def _conferir_historico(p: dict, corte: dt.date, inicio_dados: dt.date | None, texto: str) -> None:
    """A base de clientes precisa do histórico antes de corte (o começo da janela da base, numa campanha)."""
    if not inicio_dados:
        return
    if corte < inicio_dados:
        raise ValueError(f"{texto} começa antes do histórico de vendas ({inicio_dados:%d/%m/%Y})")
    if p.get("clientes") == "recuperados" and corte - dt.timedelta(days=p["dias_sem_compra"]) <= inicio_dados:
        raise ValueError(f"o histórico de vendas começa em {inicio_dados:%d/%m/%Y}: com {p['dias_sem_compra']} dias sem "
                         f"compra antes de {corte:%d/%m/%Y}, nenhum cliente teria como ser recuperado")


def validar(dados: dict, cur, regras: Regras, permitidos: frozenset[int] | None, data_ref: dt.date,
            inicio_dados: dt.date | None = None, tipo: str = "acao", hoje: dt.date | None = None,
            antes: dict | None = None) -> dict:
    """Confere uma campanha (ou um objetivo) vinda da página ou do Assistente e devolve os dados normalizados. cur:
    cursor do recorte com todos os vendedores. inicio_dados: o começo do histórico do cache (para a base e o
    crescimento). antes: a campanha que está sendo editada; se ela é de antes da 012, pode manter a base "logo
    antes" (base_periodo logo_antes) e a meta "base + N" (alvo_tipo mais). Levanta ValueError com a explicação (a IA
    lê e corrige)."""
    if tipo not in TIPOS_ITEM:
        raise ValueError(f"tipo desconhecido: {tipo!r}")
    acao = tipo == "acao"
    if not isinstance(dados, dict):
        raise ValueError(f"{'a campanha' if acao else 'o objetivo'} veio inválid{'a' if acao else 'o'}")
    nome = " ".join(str(dados.get("nome") or "").split())
    if not nome:
        raise ValueError(f"dê um nome {'à campanha' if acao else 'ao objetivo'}")
    if len(nome) > MAX_NOME:
        raise ValueError(f"o nome pode ter até {MAX_NOME} caracteres")
    m = _medida(dados, cur, regras, data_ref, inicio_dados, acao, hoje, bool(antes and antes["base_periodo"] is None))
    metrica, parametros = m["metrica"], m["parametros"]
    if parametros.get("forma") in ANTIGAS and not (antes and antes["parametros"].get("forma") == parametros["forma"]):
        raise ValueError("a cobertura da carteira agora é a positivação com a meta em % da base (metrica positivacao, "
                         "meta_em pct_base)")
    alvo_tipo = str(dados.get("alvo_tipo") or "fixo").strip().lower()
    if alvo_tipo not in ALVOS or (alvo_tipo == "mais" and not (antes and antes["alvo_tipo"] == "mais")):
        raise ValueError("alvo_tipo deve ser fixo (o número a atingir) ou pct (a base de cada um + X%)")
    if not acao and alvo_tipo != "fixo":
        raise ValueError("o objetivo tem uma meta fixa para a equipe (alvo_tipo fixo)")
    if metrica == "preco_medio":
        meta_padrao, alvo_tipo = 100.0, "fixo"  # 100% do preço-alvo
    else:
        meta_padrao = _numero(dados.get("meta_padrao"), "a meta")
        if not meta_padrao:
            raise ValueError("dê a meta" + (" (o percentual sobre a base)" if alvo_tipo == "pct" else ""))
    rotulo = " ".join(str(dados.get("rotulo") or "").split()) or rotulo_padrao(metrica, parametros)
    if len(rotulo) > MAX_ROTULO:
        raise ValueError(f"o rótulo (o nome curto da etiqueta) pode ter até {MAX_ROTULO} caracteres")
    premiacoes = _premiacoes(dados.get("premiacoes"), alvo_tipo, metrica)
    if premiacoes and not acao:
        raise ValueError("o objetivo não tem premiação: ela é das campanhas, por vendedor")

    vendedores: dict[int, float | None] = {}
    alvos_v: dict[int, dict | None] = {}  # preço médio: a meta própria é o preço-alvo de cada produto
    if acao:
        for v in _lista(dados.get("vendedores"), "vendedores"):
            bruto = v if isinstance(v, dict) else {"id": v}
            try:
                vid = int(bruto.get("id"))
            except (TypeError, ValueError):
                raise ValueError(f"código de vendedor inválido: {bruto.get('id')!r}") from None
            meta = bruto.get("meta")
            vendedores[vid] = (None if meta in (None, "") or metrica == "preco_medio"
                               else _numero(meta, f"a meta do vendedor {vid}"))
            if metrica == "preco_medio":
                alvos_v[vid] = _alvos_proprios(bruto.get("alvos_precos"), m["metas_produto"], regras, vid)
        if not vendedores:
            raise ValueError("escolha os vendedores da campanha")
        ids = sorted(vendedores)
        nomes = dict(cur.execute(f"SELECT id_vendedor, vendedor FROM vendedores WHERE id_vendedor IN ({_marcas(ids)})",
                                 ids).fetchall())
        faltam = [str(v) for v in ids if v not in nomes]
        if faltam:
            raise ValueError(f"vendedor não encontrado: {', '.join(faltam)}")
        _conferir_regiao(ids, nomes, regras, m["regiao"])
        if permitidos is not None:
            fora = [f"{nomes[v]} ({v})" for v in ids if v not in permitidos]
            if fora:
                raise ValueError(f"fora do seu acesso na Gestão: {', '.join(fora)}")
    return {
        "tipo": tipo, "nome": nome, "rotulo": rotulo, "descricao": _texto(dados.get("descricao"), "a descrição"),
        **m, "alvo_tipo": alvo_tipo, "meta_padrao": meta_padrao, "premiacoes": premiacoes,
        "vendedores": [{"id": v, "meta": vendedores[v], "alvos_precos": alvos_v.get(v)} for v in sorted(vendedores)],
    }


def _conferir_regiao(ids, nomes: dict, regras: Regras, regiao: str) -> None:
    outra = [f"{nomes[v]} ({v}) é da equipe {NOME_EQUIPE.get(g, g)}" for v in ids
             if (g := regras.grupo_vendedor(v)) not in EQUIPES_REGIAO[regiao]]
    if outra:
        raise ValueError(f"{'; '.join(outra)}: esta campanha é da região {regiao}")


def _medida(dados: dict, cur, regras: Regras, data_ref: dt.date, inicio_dados: dt.date | None, acao: bool,
            hoje: dt.date | None, antiga: bool = False, previa: bool = False) -> dict:
    """A região, o período, o que mede (com os filtros e os preços-alvo) e, na campanha, a janela da base: a parte de
    validar() que a prévia da base também usa (previa: o preço-alvo pode faltar, a base só precisa dos produtos)."""
    regiao = str(dados.get("regiao") or "").strip().upper()
    if regiao not in REGIOES:
        raise ValueError("escolha a região: ES ou BA (o Edir é da BA)")
    hoje = hoje or dt.date.today()
    inicio = _data(dados.get("inicio"), "início") if dados.get("inicio") else hoje
    if dados.get("fim"):
        fim = _data(dados.get("fim"), "fim")
    elif dados.get("semanas") not in (None, ""):
        try:
            semanas = int(dados["semanas"])
        except (TypeError, ValueError):
            raise ValueError("semanas deve ser um número inteiro") from None
        if not 1 <= semanas <= MAX_SEMANAS:
            raise ValueError(f"o prazo vai de 1 a {MAX_SEMANAS} semanas")
        fim = inicio + dt.timedelta(days=7 * semanas - 1)
    else:
        raise ValueError("dê o prazo: o número de semanas ou a data do fim")
    if fim < inicio:
        raise ValueError(f"o fim {'da campanha' if acao else 'do objetivo'} é antes do início")
    if (fim - inicio).days >= (MAX_DIAS_ACAO if acao else MAX_DIAS):
        raise ValueError(f"a campanha pode durar até {MAX_SEMANAS} semanas" if acao else "o objetivo pode durar até um ano")
    metrica, parametros = normalizar(dados.get("metrica"), dados.get("parametros"))
    if acao and parametros.get("forma") == "crescimento":
        raise ValueError("numa campanha a meta já sai da base: em vez da forma crescimento, use o total com alvo_tipo "
                         "pct (+X% sobre a base)")
    filtros = _filtros(dados.get("filtros") or {}, cur, regras)
    fora = [k for k in filtros if k not in filtros_aceitos(metrica, parametros)]
    if fora:
        raise ValueError({"efetividade": "a efetividade conta pedidos e visitas, sem produto: use só filtros de "
                                         "cliente (UF, segmento, área)",
                          "preco_medio": "no preço médio os produtos vêm da lista de preços-alvo (metas_produto); "
                                         "os filtros são só de cliente (UF, segmento, área)"}[metrica])
    com_produto = any(filtros.get(k) for k in FILTROS_PRODUTO)
    if parametros.get("clientes") in BASES_COM_PRODUTO and not com_produto:
        raise ValueError(f"para contar {BASES[parametros['clientes']]}, escolha os produtos (produtos, linhas, "
                         "categorias ou grupo)")
    if parametros.get("medida") == "volume":
        if not com_produto:
            raise ValueError("volume precisa de um filtro de produto (produtos, linhas, categorias ou grupo), para "
                             "somar quantidades da mesma unidade")
        achadas = unidades(cur, filtros, data_ref)
        if len(achadas) > 1:
            raise ValueError(f"os produtos escolhidos têm unidades diferentes ({', '.join(u or 'sem unidade' for u in achadas)}); "
                             "no volume use produtos da mesma unidade")
    base_periodo = base_inicio = base_fim = None
    if acao:
        base_periodo = str(dados.get("base_periodo") or "mes").strip().lower()
        if base_periodo == ANTIGA:
            if not antiga:
                raise ValueError(f"escolha o período da base: {', '.join(PERIODOS_BASE)} (o mesmo tamanho logo antes "
                                 "do início é só das campanhas de antes)")
            base_periodo = None
            base_inicio, base_fim = janela_base(inicio, fim)
        elif base_periodo in PERIODOS_BASE:
            base_inicio, base_fim = janela_fechada(inicio, base_periodo)
        else:
            raise ValueError(f"o período da base (base_periodo) deve ser {', '.join(PERIODOS_BASE)}")
        _conferir_historico(parametros, base_inicio, inicio_dados,
                            f"a base desta campanha ({texto_janela(base_periodo, base_inicio, base_fim)})")
    else:
        _conferir_historico(parametros, inicio, inicio_dados, f"o objetivo ({inicio:%d/%m/%Y})")
        if parametros.get("forma") == "crescimento" and inicio_dados:
            de, a = periodo_base(inicio, fim, parametros["comparar"])
            if de < inicio_dados:
                raise ValueError(f"o período de comparação ({de:%d/%m/%Y} a {a:%d/%m/%Y}) começa antes do histórico "
                                 f"de vendas ({inicio_dados:%d/%m/%Y})")
    metas_produto = _metas_produto(dados.get("metas_produto"), cur, regras, previa) if metrica == "preco_medio" else []
    return {"regiao": regiao, "inicio": inicio, "fim": fim, "metrica": metrica, "parametros": parametros,
            "filtros": filtros, "base_periodo": base_periodo, "base_inicio": base_inicio, "base_fim": base_fim,
            "metas_produto": metas_produto}


# --- base, alvo e resultado -------------------------------------------------------------------
def andamento(cur, campanha: dict, regras: Regras, cal: Calendario, data_ref: dt.date,
              permitidos: frozenset[int] | None, areas: dict | None = None, abrir: str | None = None) -> dict:
    """Realizado, meta, % e situação (pelo ritmo) de cada vendedor (só os do acesso de quem vê) e o total."""
    return calcular(cur, campanha, regras, cal, data_ref, permitidos, areas, abrir)


def situacao(c: dict, hoje: dt.date) -> str:
    """planejada, em_vigor ou encerrada (pelas datas; a campanha encerrada antes do fim também)."""
    if c["tipo"] == "acao" and (c.get("encerrada_em") or c.get("resultado_em")):
        return "encerrada"
    if hoje < c["inicio"]:
        return "planejada"
    return "encerrada" if hoje > c["fim"] else "em_vigor"


def prazo(c: dict, hoje: dt.date) -> dict:
    """Para a barra de tempo: dias da campanha, quantos faltam (0 = termina hoje) e a fração que já passou."""
    dias = (c["fim"] - c["inicio"]).days
    if hoje < c["inicio"]:
        decorrido = 0.0
    elif hoje >= c["fim"]:
        decorrido = 1.0
    else:
        decorrido = (hoje - c["inicio"]).days / dias
    return {"dias": dias + 1, "faltam": max((c["fim"] - hoje).days, 0), "comeca_em": max((c["inicio"] - hoje).days, 0),
            "decorrido": round(decorrido, 4)}


def alvo_de(alvo_tipo: str, desc: dict, base, meta) -> float | None:
    """O alvo de um vendedor, na unidade do valor (percentuais em fração). fixo: a meta; mais: a base + a meta (nos
    percentuais, em pontos); pct: a base + meta%. Sem base (ou base 0 no pct), não há alvo. Clientes e produtos
    arredondam para cima."""
    if desc["tipo"] == "preco_medio":
        return 1.0
    escala = 100 if desc["meta_em_pct"] else 1
    if alvo_tipo == "fixo":
        return meta / escala if meta else None
    if base is None or not meta:
        return None
    if alvo_tipo == "mais":
        alvo = base + meta / escala
    else:
        if not base:
            return None
        alvo = base * (1 + meta / 100)
    if desc["formato"] in ("clientes", "produtos"):
        alvo = math.ceil(alvo - 1e-9)
    return alvo


def classe_resultado(res, base, alvo) -> str:
    """ok = alvo batido (a partir de 99,95% dele); mid = melhorou sobre a base sem chegar ao alvo; bad = não passou da
    base (ou, sem base, não bateu o alvo); sem_alvo (sem base nem alvo para comparar); sem_dados (sem resultado: média
    sem divisor)."""
    if res is None:
        return "sem_dados"
    if alvo is not None and (res >= alvo or (alvo and round(res / alvo, 3) >= 1)):
        return "ok"
    if base is None:
        return "bad" if alvo is not None else "sem_alvo"
    return "mid" if res > base else "bad"


def _pct(res, alvo):
    return res / alvo if res is not None and alvo else None


def pct_da_campanha(desc: dict, pares, precos=()) -> dict:
    """O andamento da campanha contra a meta, com os pares (resultado, meta) dos vendedores que têm os dois: nos
    indicadores de soma, a soma dos resultados ÷ a soma das metas; nas médias, a média do % de cada vendedor. No
    preço médio, os aumentos feitos ÷ os pedidos, somados em R$ (precos: (pct, aumento, pedido) de cada um)."""
    pares = [(r, a) for r, a in pares if r is not None and a]
    if not pares:
        return {"meta_pct": None, "com_meta": 0}
    if desc["tipo"] == "preco_medio":
        return {"meta_pct": _redondo(progresso_preco_juntos(precos)), "com_meta": len(pares)}
    if desc["comportamento"] == "soma":
        pct = sum(r for r, _ in pares) / sum(a for _, a in pares)
    else:
        pct = sum(r / a for r, a in pares) / len(pares)
    return {"meta_pct": _redondo(pct), "com_meta": len(pares)}


def comparar(res, base, alvo) -> dict:
    """A classe, quanto do caminho da base até o alvo já foi feito e a diferença sobre a base."""
    delta = res - base if res is not None and base is not None else None
    caminho = (res - base) / (alvo - base) if None not in (res, base, alvo) and alvo != base else None
    return {"classe": classe_resultado(res, base, alvo), "delta": _redondo(delta),
            "delta_pct": _redondo(delta / base) if delta is not None and base else None,
            "caminho": _redondo(caminho)}


# --- premiação: a maior faixa que cada vendedor atinge -------------------------------------------
def pct_premiacao(sobre: str, desc: dict, res, base, alvo) -> float | None:
    """O % que decide a faixa da premiação (em fração). crescimento: (resultado − base) ÷ (meta − base), sem base a
    partir do zero e, para quem já estava na meta na base, o de manter (resultado ÷ meta); resultado: resultado ÷ meta.
    No preço médio, res já é o % da meta (o aumento feito ÷ o pedido). None = sem resultado ou sem meta."""
    if res is None:
        return None
    if desc["tipo"] == "preco_medio":
        return res
    if not alvo:
        return None
    if sobre == "crescimento" and base is not None and base < alvo:
        return (res - base) / (alvo - base)
    return res / alvo


def premio_de(premiacoes: dict | None, pct) -> dict | None:
    """O prêmio pelo % da premiação (pct_premiacao): a maior faixa atingida (com a folga da meta batida: 79,96% conta
    como 80%), a próxima e quanto falta para ela (em fração). None = a campanha não tem premiação."""
    if not premiacoes:
        return None
    faixas = premiacoes["faixas"]
    feitas = [f for f in faixas if pct is not None and round(pct * 100, 1) >= f["pct"]]
    faixa = feitas[-1] if feitas else None
    proxima = faixas[len(feitas)] if len(feitas) < len(faixas) else None
    return {"pct": _redondo(pct), "faixa": faixa and faixa["pct"], "premio": faixa and faixa["premio"],
            "valor": faixa and faixa["valor"], "proxima": proxima and proxima["pct"],
            "falta": _redondo(proxima["pct"] / 100 - pct) if proxima and pct is not None else None}


def premio_vendedor(c: dict, desc: dict, res, base, alvo, pendente: bool = False) -> dict | None:
    """O prêmio de um vendedor da campanha c com o resultado res (no preço médio, o % da meta). pendente: a base dele
    ainda não foi medida (no crescimento, sem % até ela chegar)."""
    p = c.get("premiacoes")
    if not p:
        return None
    if pendente and p["sobre"] == "crescimento":
        res = None
    return premio_de(p, pct_premiacao(p["sobre"], desc, res, base, alvo))


def total_premios(premiacoes: dict | None, premios) -> dict:
    """Quantos ganharam alguma faixa e a soma dos valores em R$ (None se nenhuma faixa tem valor)."""
    if not premiacoes:
        return {}
    ganhos = [p for p in premios if p and p["faixa"] is not None]
    com_valor = any(f["valor"] is not None for f in premiacoes["faixas"])
    return {"premiados": len(ganhos),
            "valor_premios": round(sum(p["valor"] or 0 for p in ganhos), 2) if com_valor else None}


def _reais(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def texto_premiacao(premiacoes: dict | None) -> str:
    """Como a premiação aparece para a IA ("80% → Vale-compras (R$ 100,00) · 100% → R$ 250,00; sobre o crescimento")."""
    if not premiacoes:
        return ""
    faixas = " · ".join(
        f"{_num(f['pct'], {'formato': 'pct'})}% → "
        + (f"{f['premio']} ({_reais(f['valor'])})" if f["premio"] and f["valor"] is not None
           else f["premio"] or _reais(f["valor"]))
        for f in premiacoes["faixas"])
    return f"{faixas}; o % da faixa é sobre {SOBRE[premiacoes['sobre']]}"


# --- preço médio: o % da meta sai dos preços de cada produto na base e agora ----------------------
def alvos_preco(c: dict, v: dict | None = None) -> dict[int, float]:
    """O preço-alvo de cada produto: o da campanha ou, com v (o vendedor), a meta própria dele por cima."""
    return alvos_do_vendedor({p["id"]: p["meta"] for p in c.get("metas_produto") or []}, (v or {}).get("alvos_precos"))


def classe_preco(pct: float | None, pediu: bool) -> str | None:
    """A cor do % da meta no preço médio: ok = chegou ao alvo; mid = subiu sem chegar; bad = não subiu (ou caiu). Sem
    aumento pedido (já estava no alvo na base), o % é o de manter: abaixo de 100% é que caiu abaixo do alvo (bad)."""
    if pct is None:
        return None
    return "ok" if round(pct, 3) >= 1 else "mid" if pediu and pct > 0 else "bad"


def comparar_preco(prog: dict | None, com_base: bool) -> dict:
    """comparar() no preço médio, pelo % da meta (progresso_preco), com a classe de classe_preco. delta: o aumento
    feito, em R$."""
    if prog is None:
        return {"classe": "sem_dados" if com_base else "sem_alvo", "delta": None, "delta_pct": None, "caminho": None}
    pct = prog["pct"]
    return {"classe": classe_preco(pct, prog["aumento_pedido"] > 0), "delta": _redondo(prog["aumento"]),
            "delta_pct": None, "caminho": _redondo(pct)}


def andamento_preco(c: dict, base_precos, precos, v: dict | None = None) -> dict:
    """O preço médio de um vendedor: o % da meta (resultado), a classe, o aumento feito (delta) e o pedido, em R$, e os
    preços de agora (precos_de). v: o vendedor (a meta própria dele, alvos_precos)."""
    prog = progresso_preco(base_precos, precos, alvos_preco(c, v))
    return {"resultado": _redondo(prog and prog["pct"]), "precos": precos,
            "aumento_pedido": _redondo((prog or {}).get("aumento_pedido")), **comparar_preco(prog, bool(base_precos))}


def ganho_preco(base: float | None, preco: float | None, quantidade: float | None) -> float | None:
    """O ganho (ou a perda) de um produto, pedido do usuário: (o preço de agora − o da base) × a quantidade vendida na
    campanha. Diferente do aumento do % da meta, conta também o que já estava no alvo."""
    if base is None or preco is None or not quantidade or quantidade <= 0:
        return None
    return (preco - base) * quantidade


def produtos_preco(c: dict, base_precos, precos, v: dict | None = None) -> list[dict]:
    """O preço médio de um vendedor produto a produto (a grade da página): o preço da base, o de agora, a quantidade, o
    preço-alvo dele (meta), o % até o alvo, a classe (classe_preco) e o ganho em R$ (ganho_preco)."""
    alvos = alvos_preco(c, v)
    pcts = (progresso_preco(base_precos, precos, alvos) or {}).get("produtos", {})
    saida = []
    for p in c["metas_produto"]:
        chave, agora, alvo = str(p["id"]), (precos or {}).get(str(p["id"])) or {}, alvos[p["id"]]
        base, pct = ((base_precos or {}).get(chave) or {}).get("preco"), pcts.get(chave)
        saida.append({"id": p["id"], "meta": alvo, "base": base, "preco": agora.get("preco"),
                      "quantidade": agora.get("quantidade"), "pct": _redondo(pct),
                      "classe": classe_preco(pct, base is not None and base < alvo),
                      "ganho": _redondo(ganho_preco(base, agora.get("preco"), agora.get("quantidade")))})
    return saida


def _soma(valores) -> float | None:
    valores = [x for x in valores if x is not None]
    return _redondo(sum(valores)) if valores else None


def equipe_preco(c: dict, linhas: list[dict]) -> dict:
    """A linha "Equipe" da grade do preço médio: os vendedores da tabela juntos, produto a produto. O preço da base e o
    de agora pesam pela quantidade de cada um (a da base e a de agora); o % até o alvo soma os aumentos em R$, como a
    barra da campanha (progresso_preco_juntos), cada vendedor no alvo dele; o ganho é a soma. linhas: as do detalhe."""
    produtos = []
    for p in c["metas_produto"]:
        chave, base, agora, progs = str(p["id"]), [0.0, 0.0], [0.0, 0.0], []
        for x in linhas:
            b = ((x.get("base_precos") or {}).get(chave) or {})
            if b.get("preco") is not None and (b.get("quantidade") or 0) > 0:
                base[0] += b["preco"] * b["quantidade"]
                base[1] += b["quantidade"]
            y = next((y for y in x.get("produtos") or [] if y["id"] == p["id"]), None)
            if not y or y["preco"] is None or not y["quantidade"]:
                continue
            agora[0] += y["preco"] * y["quantidade"]
            agora[1] += y["quantidade"]
            prog = progresso_preco({chave: {"preco": y["base"]}}, {chave: y}, {p["id"]: y["meta"]})
            if prog:
                progs.append((prog["pct"], prog["aumento"], prog["aumento_pedido"]))
        pct = progresso_preco_juntos(progs)
        produtos.append({"id": p["id"], "meta": p["meta"], "base": _redondo(base[0] / base[1]) if base[1] else None,
                         "preco": _redondo(agora[0] / agora[1]) if agora[1] else None,
                         "quantidade": _redondo(agora[1]) if agora[1] else None, "pct": _redondo(pct),
                         "classe": classe_preco(pct, any(d > 0 for _, _, d in progs)),
                         "ganho": _soma(y["ganho"] for x in linhas for y in x.get("produtos") or [] if y["id"] == p["id"])})
    return {"ganho": _soma(x.get("ganho") for x in linhas), "produtos": produtos}


def valor_vendedor(c: dict, medida: tuple | None, base_precos, v: dict | None = None) -> float | None:
    """O valor de um vendedor que a página mostra (as parciais, a etiqueta): o do indicador ou, no preço médio, o % da
    meta, com os preços da base dele (e a meta própria, em v). medida: (valor, numerador, denominador, preços), de
    Gestao._valores."""
    if c["metrica"] == "preco_medio":
        prog = progresso_preco(base_precos, medida[3] if medida else None, alvos_preco(c, v))
        return prog and prog["pct"]
    return medida[0] if medida else None


def _json(x) -> str | None:
    return None if x is None else json.dumps(x, ensure_ascii=False)


def _em_ordem(itens: list[dict]) -> list[dict]:
    """Em vigor (pelo fim mais perto), depois as planejadas e por fim as encerradas, da mais recente para a mais
    antiga."""
    ordem = {"em_vigor": 0, "planejada": 1}
    correm = sorted((a for a in itens if a["situacao"] != "encerrada"),
                    key=lambda a: (ordem[a["situacao"]], a["fim"], a["id"]))
    acabaram = sorted((a for a in itens if a["situacao"] == "encerrada"), key=lambda a: (a["fim"], a["id"]), reverse=True)
    return correm + acabaram


def _num(v: float, desc: dict) -> str:
    casas = 0 if desc["formato"] in ("clientes", "produtos") else (2 if desc["formato"] in ("razao", "moeda") else 1)
    t = f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return t.rstrip("0").rstrip(",") if "," in t else t


def texto_alvo(alvo_tipo: str, meta: float, desc: dict) -> str:
    """Como a meta aparece para a IA e no rascunho ("+10% sobre a base de cada um")."""
    if desc["tipo"] == "preco_medio":
        return ("o preço-alvo de cada produto; o % da meta é o aumento de preço feito sobre a base de cada um ÷ o "
                "aumento até o alvo")
    if alvo_tipo == "pct":
        return f"+{_num(meta, {'formato': 'pct'})}% sobre a base de cada um"
    if alvo_tipo == "mais":
        sufixo = " p.p." if desc["meta_em_pct"] else ""
        return f"+{_num(meta, desc)}{sufixo} sobre a base de cada um"
    return f"{_num(meta, desc)}{'%' if desc['meta_em_pct'] else ''} ({desc.get('rotulo_meta') or 'para cada um'})"


def texto_janela(periodo: str | None, de: dt.date, ate: dt.date) -> str:
    """A janela da base em texto ("setembro/2026", "o trimestre de julho a setembro/2026"); None = a regra de antes."""
    if periodo is None:
        return f"{de:%d/%m/%Y} a {ate:%d/%m/%Y}, o mesmo tamanho logo antes do início"
    if periodo in ("semana", "quinzena"):
        return f"a {periodo} de {de:%d/%m} a {ate:%d/%m/%Y}"
    if periodo == "mes":
        return f"{MESES[de.month - 1]}/{de.year}"
    if periodo == "ano":
        return f"o ano de {de.year}"
    return f"o {periodo} de {MESES[de.month - 1]} a {MESES[ate.month - 1]}/{ate.year}"


# --- do banco para a página -------------------------------------------------------------------
def _vendedor(linha) -> dict:
    v = dict(zip(_COLUNAS_V, linha))
    return {"id": v["id_vendedor"], "meta": _float(v["meta"]), "base": _float(v["base"]),
            "base_num": _float(v["base_num"]), "base_den": _float(v["base_den"]), "base_em": hora(v["base_em"]),
            "resultado": _float(v["resultado"]), "resultado_num": _float(v["resultado_num"]),
            "resultado_den": _float(v["resultado_den"]), "parciais": v["parciais"], "entrou_em": hora(v["entrou_em"]),
            "base_precos": v["base_precos"], "resultado_precos": v["resultado_precos"], "alvos_precos": v["alvos_precos"],
            "base_cobertura": v["base_cobertura"], "resultado_cobertura": v["resultado_cobertura"]}


def _campanha(linha, vendedores: list[dict], produtos: list[dict]) -> dict:
    c = dict(zip(_COLUNAS, linha))
    c.update(parametros=c["parametros"] or {}, filtros=c["filtros"] or {}, meta_padrao=float(c["meta_padrao"]),
             rascunho=str(c["rascunho"]) if c["rascunho"] else None, vendedores=vendedores, metas_produto=produtos)
    for k in ("criada_em", "atualizada_em", "encerrada_em", "resultado_em"):
        c[k] = hora(c[k])
    return c


def publica(c: dict) -> dict:
    """A campanha ou o objetivo como a página e a IA recebem (datas em texto e o descritor do que mede)."""
    datas = {k: c[k].isoformat() if c.get(k) else None for k in ("inicio", "fim", "base_inicio", "base_fim")}
    return {**c, **datas, "indicador": descritor(c["metrica"], c["parametros"])}


def dias_do_nome(nome: str) -> list[int]:
    """Dias de atendimento (ISO) que o nome da área diz: "TEIXEIRA (SEXTA)" = [5]; "LORENA CENTRAL (SEGUNDA A
    SEXTA)" = [1..5]; "EUNÁPOLIS CENTRAL (SEGUNDA E TERÇA)" = [1, 2]. Só uma sugestão: quem decide é o administrador."""
    t = _chave(nome).upper()
    dias = "|".join(DIAS_SEMANA)
    intervalo = re.search(rf"\b({dias})\s+(?:A|ATE)\s+({dias})\b", t)
    if intervalo:
        a, b = DIAS_SEMANA[intervalo.group(1)], DIAS_SEMANA[intervalo.group(2)]
        return list(range(a, b + 1)) if a <= b else []
    return sorted({DIAS_SEMANA[d] for d in re.findall(rf"\b({dias})\b", t)})


class _Contas:
    """O que uma leitura usa nas contas: o recorte com todos os vendedores (e as contas guardadas nele), um cursor,
    as regras, o calendário, a data dos dados e os dias de atendimento das áreas (lidos uma vez)."""

    def __init__(self, gestao: "Gestao"):
        self.gestao = gestao
        self.recorte = gestao._recorte()
        self.cur = self.recorte.cursor()
        self.regras = gestao.calc.regras()
        self.cal = gestao.calc.calendario(self.regras)
        self.data_ref = gestao._data_ref()
        self._areas = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.cur.close()

    def memo(self, chave, fazer):
        """A conta guardada no recorte, ou feita agora. Lê uma vez só e devolve o valor que tem na mão: outra leitura
        ao mesmo tempo (o site e a API pública) pode limpar o dicionário entre a conferência e a leitura."""
        memo = self.recorte.memo
        valor = memo.get(chave, _FALTA)
        if valor is _FALTA:
            valor = fazer()
            if len(memo) > MAX_MEMO:
                memo.clear()
            memo[chave] = valor
        return valor

    def areas(self, c: dict) -> tuple[dict | None, str | None]:
        """Os dias de atendimento (e a versão deles, para as contas guardadas), só para a efetividade."""
        if c["metrica"] != "efetividade":
            return None, None
        if self.gestao.calc.cache.sem_pedidos:
            raise SemDados("os pedidos de venda ainda não chegaram do computador da empresa; a efetividade aparece "
                           "depois da próxima atualização")
        if self.gestao.calc.cache.sem_rede:  # sem ela, as bases gravadas sairiam com todos os clientes semanais
            raise SemDados("a frequência de compra dos clientes (rede) ainda não chegou do computador da empresa; a "
                           "efetividade aparece depois da próxima atualização")
        if self._areas is None:
            self._areas = self.gestao._areas()
        return self._areas, json.dumps(sorted(self._areas.items()))

    def unidade(self, c: dict) -> str:
        if c["parametros"].get("medida") != "volume":
            return ""
        achadas = self.memo(("unidade", json.dumps(c["filtros"], sort_keys=True)),
                            lambda: unidades(self.cur, c["filtros"], self.data_ref))
        return achadas[0] if len(achadas) == 1 else "/".join(achadas)

    def descritor(self, c: dict) -> dict:
        return descritor(c["metrica"], c["parametros"], self.unidade(c))

    def produtos(self, c: dict) -> list[dict] | None:
        """Preço médio: os produtos da campanha com o nome, a unidade e o preço-alvo (para a página)."""
        if c["metrica"] != "preco_medio" or not c["metas_produto"]:
            return None
        ids = [p["id"] for p in c["metas_produto"]]
        info = {p: (n, (u or "").strip().upper()) for p, n, u in self.cur.execute(
            f"SELECT id_produto, produto, unidade FROM produtos WHERE id_produto IN ({_marcas(ids)})", ids).fetchall()}
        return [{"id": p["id"], "nome": info.get(p["id"], (f"Produto {p['id']}", ""))[0],
                 "unidade": info.get(p["id"], ("", ""))[1], "meta": p["meta"]} for p in c["metas_produto"]]

    def nomes(self, ids) -> dict[int, tuple[str, str]]:
        ids = sorted(set(ids))
        if not ids:
            return {}
        return {v: (n, e) for v, n, e in self.cur.execute(
            f"SELECT id_vendedor, vendedor, equipe FROM vendedores WHERE id_vendedor IN ({_marcas(ids)})", ids).fetchall()}


# --- campanhas e objetivos no banco ---------------------------------------------------------------
class Gestao:
    def __init__(self, banco, calc, assistente, hoje=None):
        """assistente: o bi/assistente.py, de onde vêm o recorte com todos os vendedores e o escopo em ids. hoje: a
        função que dá a data de hoje (os testes fixam)."""
        self.banco = banco
        self.calc = calc
        self.assistente = assistente
        self.hoje = hoje or dt.date.today
        # As listas de clientes do painel de desempenho (bi/metas_clientes.py, as mesmas da página Metas): ligadas pelo
        # app.py, que monta o mix ideal do CRM depois da Gestão.
        self.listas_clientes = None

    # --- dados do ERP ------------------------------------------------------------------------
    def _conferir_dados(self) -> None:
        cache = self.calc.cache
        if not cache.pronto():
            raise SemDados("os dados de vendas ainda estão sendo preparados; os números aparecem quando ficarem prontos")
        if cache.sem_detalhe:
            raise SemDados("os dados por cliente ainda não chegaram do computador da empresa; os números aparecem "
                           "depois da próxima atualização")

    def _recorte(self):
        self._conferir_dados()
        # Só as consultas da Gestão rodam aqui; com o crédito, divide o recorte com o Assistente do administrador.
        return self.assistente.recorte(None, credito=True)

    def _cursor(self):
        return self._recorte().cursor()

    def _contas(self) -> _Contas:
        return _Contas(self)

    def _data_ref(self) -> dt.date:
        return self.calc.cache.data_ref() or self.hoje()

    def _inicio_dados(self) -> dt.date:
        return self.calc.cache.inicio

    def ids(self, escopo) -> frozenset[int] | None:
        """escopo: (vendedores, equipes) de bi/acesso.py escopo_vendedores -> os ids (None = todos)."""
        vendedores, equipes = escopo
        if vendedores is None and equipes is None:
            return None
        self._conferir_dados()
        return self.assistente.ids_do_escopo(vendedores, equipes)

    def _catalogo(self, k: _Contas) -> list[dict]:
        return k.memo(("catalogo_vendedores",), self.assistente.catalogo_vendedores)

    def regioes(self, k: _Contas, ids) -> list[str]:
        """As regiões que a pessoa vê: as dos vendedores do acesso dela (o administrador, as duas)."""
        if ids is None:
            return list(REGIOES)
        tem = {regiao_do_grupo(v["equipe"]) for v in self._catalogo(k) if v["id"] in ids}
        return [r for r in REGIOES if r in tem]

    def catalogo(self, escopo) -> dict:
        """O que o formulário oferece: vendedores do acesso (com venda nos últimos 12 meses), produtos vendidos nos
        últimos 12 meses (sem os "não conta", com o preço médio dos últimos 90 dias), linhas, categorias, UFs,
        segmentos e áreas comerciais, os tipos de indicador e as regiões."""
        cur = self._cursor()
        try:
            ids = self.ids(escopo)
            vendedores = [v for v in self.assistente.catalogo_vendedores() if ids is None or v["id"] in ids]
            data_ref = self._data_ref()
            desde = data_ref - dt.timedelta(days=365)
            precos = dict(cur.execute(
                "SELECT id_produto, SUM(valor_liquido) / NULLIF(SUM(quantidade), 0) FROM faturamento "
                "WHERE data > ? GROUP BY 1", [data_ref - dt.timedelta(days=90)]).fetchall())
            produtos = [{"id": p, "nome": n, "unidade": (u or "").strip().upper(), "linha": li, "grupo": g,
                         "categoria": c, "venda_12m": round(v or 0, 2),
                         "preco_90d": round(precos[p], 2) if precos.get(p) and precos[p] > 0 else None}
                        for p, n, u, li, g, c, v in cur.execute(
                "WITH v AS (SELECT id_produto, SUM(valor) AS venda FROM _vendas WHERE data > ? GROUP BY 1) "
                "SELECT p.id_produto, p.produto, p.unidade, p.linha, p.grupo, p.categoria, v.venda FROM produtos p "
                "JOIN v USING (id_produto) WHERE p.grupo <> 'fora' ORDER BY v.venda DESC", [desde]).fetchall()]
            linhas = sorted({p["linha"] for p in produtos if p["linha"]})
            clientes = cur.execute("SELECT DISTINCT uf, segmento, area FROM clientes WHERE ultima_compra > ?",
                                   [desde]).fetchall()
        finally:
            cur.close()
        regras = self.calc.regras()
        equipes = [{"id": e, "nome": NOME_EQUIPE[e]} for e in (*EQUIPES, "OCULTO") if any(v["equipe"] == e for v in vendedores)]
        return {
            "vendedores": vendedores, "equipes": equipes, "produtos": produtos, "linhas": linhas,
            "categorias": regras.categorias, "grupos": list(GRUPOS),
            "ufs": sorted({u for u, _, _ in clientes if u}), "segmentos": sorted({s for _, s, _ in clientes if s}),
            "areas": sorted({a for _, _, a in clientes if a}), "inicio_dados": self._inicio_dados().isoformat(),
            "tipos": tipos(), "regioes": [{"id": r, "equipes": list(EQUIPES_REGIAO[r])} for r in REGIOES],
            "alvos": ALVOS,
        }

    def _areas(self) -> dict[int, list[int]]:
        """Dias de atendimento de cada área ({id_area: [dias ISO]}; [] = área não atendida)."""
        with self.banco.conexao() as con:
            return {a: list(d) for a, d in con.execute("SELECT id_area, dias FROM areas_atendimento")}

    def faturamento_das_areas(self) -> dict[int, dict]:
        """O dia de faturamento de cada área ({id_area: {"dias": [1 = segunda ... 6 = sábado], "quinzenal": data de
        referência ou None}}), para o ritmo das Metas da Bahia (bi/faturamentos.py). Área fora daqui = sem dia de
        faturamento. Sem o banco agora, devolve vazio: a página Metas segue pelos dias úteis."""
        try:
            with self.banco.conexao() as con:
                return {a: {"dias": list(d), "quinzenal": q}
                        for a, d, q in con.execute("SELECT id_area, dias, quinzenal FROM areas_faturamento")}
        except BancoForaDoAr:
            return {}

    # --- contas ------------------------------------------------------------------------------
    def _valores(self, k: _Contas, c: dict, ids, inicio: dt.date, ate: dt.date) -> dict[int, tuple]:
        """{vendedor: (valor, numerador, denominador, preços, cobertura)} do indicador entre inicio e ate (guardado no
        recorte quando a campanha já está gravada: c["id"]). preços: no preço médio, o de cada produto (precos_de);
        cobertura: na positivação de todos os clientes, a de indicadores._cobertura (None enquanto o histórico da
        carteira não chega: a positivação em % da base espera, SemDados); nos outros tipos, None."""
        ids = sorted(ids)
        if not ids or ate < inicio:
            return {}
        areas, versao_areas = k.areas(c)

        def fazer():
            m = medir(k.cur, c, ids, inicio, ate, areas)
            desc = descritor(c["metrica"], c["parametros"])
            preco = c["metrica"] == "preco_medio"
            coberturas = m.get("cobertura", {})
            if desc["meta_em"] == "pct_base" and any(x["pendente"] for x in coberturas.values()):
                raise SemDados("o histórico da carteira ainda não chegou do computador da empresa; a cobertura (% da "
                               "base) aparece depois da próxima atualização")
            saida = {}
            for v in ids:
                x, cob = m["vend"].get(v), coberturas.get(v)
                saida[v] = (valor_de(desc["comportamento"], x), (x or {}).get("num", 0.0), (x or {}).get("den"),
                            precos_de((x or {}).get("produtos")) if preco else None,
                            None if cob is None or cob["pendente"] else cob)
            return saida
        if c.get("id") is None:
            return fazer()
        return k.memo(("valores", c["id"], c["versao"], tuple(ids), inicio, ate, versao_areas), fazer)

    def _bases(self, k: _Contas, c: dict, ids) -> dict[int, tuple]:
        """A base dos vendedores: o indicador na janela da base ({} se os dados ainda não cobrem a janela). A cópia com
        as datas da janela faz a base de clientes (novos, recuperados...) contar a partir do começo da janela; na
        cobertura de uma base de mais de 31 dias, cada mês usa os ativos do seu primeiro dia (lista_por_mes)."""
        if not ids or k.data_ref < c["base_fim"]:
            return {}
        janela = {**c, "inicio": c["base_inicio"], "fim": c["base_fim"], "lista_por_mes": True}
        return self._valores(k, janela, ids, c["base_inicio"], c["base_fim"])

    def _parciais(self, k: _Contas, c: dict, ids) -> list[dict]:
        """O valor acumulado ao fim de cada semana completa da campanha (antes da última), até onde os dados vão."""
        saida, i = [], 1
        limite = min(c["fim"], k.data_ref)
        while True:
            ate = c["inicio"] + dt.timedelta(days=7 * i - 1)
            if ate >= c["fim"] or ate > limite:
                return saida
            saida.append({"semana": i, "ate": ate, "valores": self._valores(k, c, ids, c["inicio"], ate)})
            i += 1

    def _resultado(self, k: _Contas, c: dict, base_precos: dict) -> dict:
        """O resultado de cada vendedor e as parciais (o valor que a página mostra: no preço médio, o % da meta, com os
        preços da base de cada um, base_precos: {vendedor: preços})."""
        por_id = {v["id"]: v for v in c["vendedores"]}
        parciais = self._parciais(k, c, list(por_id))
        return {"valores": self._valores(k, c, list(por_id), c["inicio"], c["fim"]),
                "parciais": {vid: [{"semana": p["semana"], "ate": p["ate"].isoformat(),
                                    "valor": _redondo(valor_vendedor(c, p["valores"].get(vid), base_precos.get(vid), v))}
                                   for p in parciais] for vid, v in por_id.items()}}

    @staticmethod
    def _precos_base(c: dict, bases: dict) -> dict:
        """{vendedor: preços da base} (preço médio), com as bases que acabaram de ser medidas."""
        return {v["id"]: bases[v["id"]][3] if v["id"] in bases else v.get("base_precos") for v in c["vendedores"]}

    @staticmethod
    def _meta_v(c: dict, v: dict) -> float:
        return c["meta_padrao"] if v.get("meta") is None else v["meta"]

    @staticmethod
    def _retrato(c: dict, base, alvo, base_precos=None, v: dict | None = None) -> dict:
        """O que o histórico guarda de uma campanha no momento do evento (no preço médio, também os preços da base e os
        preços-alvo do vendedor v: os da campanha ou a meta própria dele)."""
        r = {"nome": c["nome"], "rotulo": c["rotulo"], "inicio": c["inicio"].isoformat(), "fim": c["fim"].isoformat(),
             "base_periodo": c.get("base_periodo"), "base_inicio": c["base_inicio"].isoformat(),
             "base_fim": c["base_fim"].isoformat(), "alvo_tipo": c["alvo_tipo"], "base": _redondo(base),
             "alvo": _redondo(alvo),
             "vendedores": len(c["vendedores"])}
        if c["metrica"] == "preco_medio":
            r.update(base_precos=base_precos, alvos={str(p): m for p, m in alvos_preco(c, v).items()})
        if c.get("premiacoes"):  # o que foi prometido (as faixas do momento)
            r["premiacoes"] = c["premiacoes"]
        return r

    @staticmethod
    def _evento(con, vid: int, campanha, tipo: str, dados: dict, usuario: dict | None, texto: str = "") -> None:
        con.execute("INSERT INTO gestao_eventos (id_vendedor, campanha, tipo, texto, dados, criada_por, criada_por_nome) "
                    "VALUES (%s, %s, %s, %s, %s::jsonb, (SELECT id FROM usuarios WHERE id = %s), %s)",
                    [vid, campanha, tipo, texto, json.dumps(dados, ensure_ascii=False),
                     usuario["id"] if usuario else None, usuario["nome"] if usuario else "painel"])

    def _gravar_bases(self, con, c: dict, desc: dict, bases: dict) -> None:
        """Grava as bases medidas e completa o retrato dos eventos que estavam com a base pendente."""
        por_id = {v["id"]: v for v in c["vendedores"]}
        for vid, (valor, num, den, precos, cobertura) in bases.items():
            con.execute("UPDATE campanha_vendedores SET base = %s, base_num = %s, base_den = %s, base_precos = %s::jsonb, "
                        "base_cobertura = %s::jsonb, base_em = now() WHERE campanha = %s AND id_vendedor = %s",
                        [valor, num, den, _json(precos), _json(cobertura), c["id"], vid])
            alvo = alvo_de(c["alvo_tipo"], desc, valor, self._meta_v(c, por_id.get(vid, {})))
            con.execute("UPDATE gestao_eventos SET dados = dados || %s::jsonb WHERE campanha = %s AND id_vendedor = %s "
                        "AND dados->>'base_pendente' = 'true'",
                        [json.dumps({"base": _redondo(valor), "alvo": _redondo(alvo), "base_pendente": False,
                                     **({"base_precos": precos} if precos is not None else {})}), c["id"], vid])

    def _congelar(self, con, c: dict, desc: dict, bases: dict, resultado: dict) -> None:
        """Congela o resultado de cada vendedor (com as parciais) e põe o evento no histórico de cada um."""
        precos_base = self._precos_base(c, bases)
        for v in c["vendedores"]:
            vid = v["id"]
            base = bases[vid][0] if vid in bases else v["base"]
            res, num, den, precos, cobertura = resultado["valores"].get(vid, (None,) * 5)
            alvo = alvo_de(c["alvo_tipo"], desc, base, self._meta_v(c, v))
            con.execute("UPDATE campanha_vendedores SET resultado = %s, resultado_num = %s, resultado_den = %s, "
                        "resultado_precos = %s::jsonb, resultado_cobertura = %s::jsonb, parciais = %s::jsonb "
                        "WHERE campanha = %s AND id_vendedor = %s",
                        [res, num, den, _json(precos), _json(cobertura), json.dumps(resultado["parciais"].get(vid, [])),
                         c["id"], vid])
            fim = (andamento_preco(c, precos_base[vid], precos, v) if c["metrica"] == "preco_medio"
                   else {"resultado": _redondo(res), **comparar(res, base, alvo)})
            if c.get("premiacoes"):
                fim["premio"] = premio_vendedor(c, desc, fim["resultado"] if c["metrica"] == "preco_medio" else res,
                                                base, alvo, vid not in bases and v["base_em"] is None)
            self._evento(con, vid, c["id"], "resultado", {**self._retrato(c, base, alvo, precos_base[vid], v), **fim}, None)
        con.execute("UPDATE campanhas SET resultado_em = now(), status = 'concluida' WHERE id = %s", [c["id"]])

    @staticmethod
    def _premio_congelado(c: dict, desc: dict, v: dict, base, alvo) -> dict | None:
        """O prêmio do vendedor v (como lido do banco) com o resultado congelado e as faixas de c."""
        if c["metrica"] == "preco_medio":
            res = andamento_preco(c, v["base_precos"] if v["base_em"] else None, v["resultado_precos"], v)["resultado"]
        else:
            res = v["resultado"]
        return premio_vendedor(c, desc, res, base, alvo, v["base_em"] is None)

    @staticmethod
    def _travar_versao(con, c: dict) -> bool:
        atual = con.execute("SELECT versao FROM campanhas WHERE id = %s FOR UPDATE", [c["id"]]).fetchone()
        return bool(atual) and atual[0] == c["versao"]

    def _pendencias(self, k: _Contas, acoes: list[dict]) -> bool:
        """Mede as bases que os dados já cobrem e congela o resultado das campanhas vencidas (o DuckDB fora da transação;
        a gravação desiste se a campanha mudou no meio, e a próxima leitura refaz). True se gravou alguma coisa."""
        gravou = False
        for c in acoes:
            if c["tipo"] != "acao" or c["arquivada"]:
                continue
            preco = c["metrica"] == "preco_medio"  # base de antes da 013, de vários produtos: sem os preços, mede de novo
            pendentes = [v["id"] for v in c["vendedores"] if v["base_em"] is None or (preco and v["base_precos"] is None)]
            medir_base = bool(pendentes) and k.data_ref >= c["base_fim"]
            # positivação com a base gravada sem a cobertura (de antes da 016, ou com o histórico atrasado): mede só ela
            so_cobertura = ([v["id"] for v in c["vendedores"] if v["base_em"] is not None and v["base_cobertura"] is None]
                            if descritor(c["metrica"], c["parametros"])["cobertura"] and k.data_ref >= c["base_fim"]
                            else [])
            vence = c["resultado_em"] is None and c["inicio"] <= k.data_ref and (
                c["encerrada_em"] is not None or k.data_ref >= c["fim"] + dt.timedelta(days=FOLGA_CONGELAR))
            if not (medir_base or vence or so_cobertura):
                continue
            try:
                bases = self._bases(k, c, pendentes) if medir_base else {}
                coberturas = {vid: b[4] for vid, b in self._bases(k, c, so_cobertura).items() if b[4] is not None}
                resultado = self._resultado(k, c, self._precos_base(c, bases)) if vence else None
            except SemDados:
                continue
            if not (bases or coberturas or resultado):
                continue
            desc = descritor(c["metrica"], c["parametros"])
            with self.banco.conexao() as con:
                if not self._travar_versao(con, c):
                    continue
                self._gravar_bases(con, c, desc, bases)
                for vid, cobertura in coberturas.items():
                    con.execute("UPDATE campanha_vendedores SET base_cobertura = %s::jsonb WHERE campanha = %s "
                                "AND id_vendedor = %s AND base_em IS NOT NULL", [_json(cobertura), c["id"], vid])
                if resultado is not None:
                    self._congelar(con, c, desc, bases, resultado)
                con.execute("UPDATE campanhas SET versao = versao + 1 WHERE id = %s", [c["id"]])
            gravou = True
        return gravou

    def _estado(self, k: _Contas, c: dict, hoje: dt.date, desc: dict) -> dict:
        """Base, alvo e (na campanha encerrada) o resultado de cada vendedor: o congelado, ou o provisório enquanto os
        dados não passam do fim. No preço médio, também os preços da base (base_precos) e os do resultado (precos); o
        resultado é o % da meta."""
        sit = situacao(c, hoje)
        congelado = c["resultado_em"] is not None
        preco = c["metrica"] == "preco_medio"
        vivo, aviso = {}, None
        if sit == "encerrada" and not congelado and c["inicio"] <= k.data_ref:
            try:
                vivo = self._valores(k, c, [v["id"] for v in c["vendedores"]], c["inicio"], min(c["fim"], k.data_ref))
            except SemDados as e:
                aviso = str(e)
        vendedores = {}
        for v in c["vendedores"]:
            base = v["base"] if v["base_em"] else None
            alvo = alvo_de(c["alvo_tipo"], desc, base, self._meta_v(c, v))
            item = {"base": _redondo(base), "base_pendente": v["base_em"] is None, "alvo": _redondo(alvo),
                    "meta": self._meta_v(c, v), "resultado": None,
                    "base_cobertura": v["base_cobertura"] if v["base_em"] else None}
            if preco:
                item.update(base_precos=v["base_precos"] if v["base_em"] else None, alvos_precos=v["alvos_precos"])
            if (congelado or vivo) and preco:
                precos = v["resultado_precos"] if congelado else (vivo.get(v["id"]) or (None,) * 4)[3]
                item.update(andamento_preco(c, item["base_precos"], precos, v))
            elif congelado or vivo:
                res = v["resultado"] if congelado else vivo.get(v["id"], (None,))[0]
                item.update(resultado=_redondo(res), **comparar(res, base, alvo),
                            cobertura=v["resultado_cobertura"] if congelado else (vivo.get(v["id"]) or (None,) * 5)[4])
            if (congelado or vivo) and c.get("premiacoes"):
                item["premio"] = premio_vendedor(c, desc, item["resultado"] if preco else res, base, alvo,
                                                 item["base_pendente"])
            vendedores[v["id"]] = item
        return {"situacao": sit, "congelado": congelado, "provisorio": sit == "encerrada" and not congelado,
                "vendedores": vendedores, "aviso": aviso}

    # --- leitura -----------------------------------------------------------------------------
    @staticmethod
    def _ler(con, onde: str, params: list, travar: bool = False) -> list[dict]:
        linhas = con.execute(f"SELECT {_CAMPOS} FROM campanhas c WHERE {onde} ORDER BY c.fim, c.id"
                             + (" FOR UPDATE" if travar else ""), params).fetchall()
        vendedores, produtos = defaultdict(list), defaultdict(list)
        if linhas:
            ids = [[ln[0] for ln in linhas]]
            for ln in con.execute(f"SELECT campanha, {', '.join(_COLUNAS_V)} FROM campanha_vendedores "
                                  "WHERE campanha = ANY(%s) ORDER BY campanha, id_vendedor", ids):
                vendedores[ln[0]].append(_vendedor(ln[1:]))
            for camp, pid, meta in con.execute(
                    "SELECT campanha, id_produto, meta FROM campanha_produtos WHERE campanha = ANY(%s) "
                    "ORDER BY campanha, id_produto", ids):
                produtos[camp].append({"id": pid, "meta": float(meta)})
        return [_campanha(ln, vendedores[ln[0]], produtos[ln[0]]) for ln in linhas]

    def _uma(self, con, id_, tipo: str | None = None, travar: bool = False) -> dict:
        nome = TIPOS_ITEM.get(tipo, "item")
        try:
            id_ = int(id_)
        except (TypeError, ValueError):
            raise NaoEncontrada(f"{nome} não encontrad{'o' if tipo == 'objetivo' else 'a'}") from None
        onde, params = "c.id = %s", [id_]
        if tipo:
            onde, params = onde + " AND c.tipo = %s", [id_, tipo]
        achadas = self._ler(con, onde, params, travar)
        if not achadas:
            raise NaoEncontrada(f"{nome} não encontrad{'o' if tipo == 'objetivo' else 'a'}; pode ter sido excluíd"
                                f"{'o' if tipo == 'objetivo' else 'a'}")
        return achadas[0]

    @staticmethod
    def _visivel(c: dict, ids) -> bool:
        return ids is None or any(v["id"] in ids for v in c["vendedores"])

    def _ler_regiao(self, regiao: str, hoje: dt.date) -> list[dict]:
        """As campanhas e os objetivos que o quadro da região mostra, sem os arquivados: a campanha encerrada, por 30
        dias depois do fim (ou até o resultado congelar); o objetivo, por 7 dias depois do fim."""
        with self.banco.conexao() as con:
            return self._ler(con, "NOT c.arquivada AND c.regiao = %s AND ((c.tipo = 'objetivo' AND c.fim >= %s) OR "
                                  "(c.tipo = 'acao' AND (c.fim >= %s OR c.resultado_em IS NULL)))",
                             [regiao, hoje - dt.timedelta(days=DIAS_OBJETIVO), hoje - dt.timedelta(days=DIAS_ENCERRADAS)])

    def _time(self, k: _Contas, regiao: str, meses) -> set[int]:
        """A equipe da região: os vendedores com meta (a planilha METAS, com as aprovadas no painel por cima) em algum
        dos meses, como na página Metas. Contas da casa (venda interna, funcionário, produtor) não têm meta e ficam
        fora."""
        equipes = EQUIPES_REGIAO[regiao]
        return {m["id_vendedor"] for m in self.calc.metas.dados()
                if m["mes"] in meses and k.regras.grupo_vendedor(m["id_vendedor"]) in equipes}

    def _time_padrao(self, k: _Contas, regiao: str) -> set[int]:
        """A equipe do mês das metas (o mesmo da página Metas); sem planilha, quem vendeu nos últimos 12 meses."""
        padrao = self.calc.opcoes()["padrao"]
        time = self._time(k, regiao, {dt.date(padrao["ano"], padrao["mes"], 1)}) if padrao else set()
        return time or {v["id"] for v in self._catalogo(k) if v["equipe"] in EQUIPES_REGIAO[regiao] and not v["inativo"]}

    def _objetivo(self, k: _Contas, o: dict, ids, time_padrao: set[int]) -> tuple[dict, dict | None]:
        """O andamento do objetivo, com a equipe dos meses dele (só os vendedores do acesso de quem vê), e quantos
        da equipe contaram quando a pessoa vê só parte dela."""
        meses, d = set(), o["inicio"].replace(day=1)
        while d <= o["fim"]:
            meses.add(d)
            d = (d + dt.timedelta(days=32)).replace(day=1)
        time = self._time(k, o["regiao"], meses) or time_padrao
        conta = sorted(time if ids is None else time & ids)
        parcial = None if ids is None or time <= ids else {"vendedores": len(conta), "total": len(time)}
        areas, versao_areas = k.areas(o)
        a = k.memo(("objetivo", o["id"], o["versao"], tuple(conta), versao_areas),
                   lambda: total_equipe(k.cur, o, conta, k.cal, k.data_ref, o["regiao"], areas))
        return a, parcial

    def _cartao_objetivo(self, k: _Contas, o: dict, ids, hoje: dt.date, time_padrao: set[int]) -> dict:
        item = {**publica(o), "situacao": situacao(o, hoje), "prazo": prazo(o, hoje), "parcial": None,
                "andamento": None, "aviso": None}
        try:
            item["andamento"], item["parcial"] = self._objetivo(k, o, ids, time_padrao)
            item["indicador"] = item["andamento"]["indicador"]
        except SemDados as e:
            item["aviso"] = str(e)
        item.pop("vendedores", None)
        return item

    def quadro(self, usuario: dict, escopo, regiao: str | None = None) -> dict:
        """A página de uma região: os objetivos, as campanhas (com o tempo, o % da campanha e quantos ficaram no alvo) e
        um quadrado por vendedor do acesso (a equipe do mês das metas e quem está numa campanha que ainda corre), com
        uma etiqueta por campanha em vigor (o % da meta dele até agora)."""
        admin = usuario["papel"] == "admin"
        hoje = self.hoje()
        saida = {"regiao": None, "regioes": [], "hoje": hoje.isoformat(), "data_ref": self.calc.cache.info.get("data_ref"),
                 "pode_editar": admin, "aviso": None, "objetivos": [], "acoes": [], "vendedores": []}
        try:
            k = self._contas()
        except SemDados as e:
            saida["aviso"] = str(e)
            return saida
        with k:
            ids = self.ids(escopo)
            regioes = self.regioes(k, ids)
            saida["regioes"] = regioes
            if not regioes:
                saida["aviso"] = "nenhum vendedor no seu acesso; fale com o administrador"
                return saida
            regiao = str(regiao or "").strip().upper() or regioes[0]
            if regiao not in REGIOES:
                raise ValueError(f"região desconhecida: {regiao!r} (use ES ou BA)")
            if regiao not in regioes:
                raise PermissionError(f"seu acesso na Gestão não inclui vendedores da região {regiao}")
            saida["regiao"] = regiao
            itens = self._ler_regiao(regiao, hoje)
            if self._pendencias(k, itens):
                itens = self._ler_regiao(regiao, hoje)
            acoes = [c for c in itens if c["tipo"] == "acao" and self._visivel(c, ids)]
            catalogo = self._catalogo(k)
            time = self._time_padrao(k, regiao)
            saida["objetivos"] = [self._cartao_objetivo(k, o, ids, hoje, time)
                                  for o in sorted((c for c in itens if c["tipo"] == "objetivo"),
                                                  key=lambda o: (o["inicio"], o["id"]))]

            etiquetas: dict[int, list] = defaultdict(list)
            cartoes = []
            for c in acoes:
                desc = k.descritor(c)
                estado = self._estado(k, c, hoje, desc)
                visiveis = [vid for vid in estado["vendedores"] if ids is None or vid in ids]
                encerrada = estado["situacao"] == "encerrada"
                em_vigor = estado["situacao"] == "em_vigor"
                aviso = estado["aviso"]
                vivo = {}
                if em_vigor and c["inicio"] <= k.data_ref:
                    try:
                        vivo = self._valores(k, c, visiveis, c["inicio"], min(c["fim"], k.data_ref))
                    except SemDados as e:
                        aviso = str(e)
                pares = {}  # vendedor -> (resultado até agora ou final, meta); no preço médio, (% da meta, 1)
                precos = []  # preço médio: (% da meta, aumento feito, aumento pedido) de cada um
                for vid in visiveis:
                    e = estado["vendedores"][vid]
                    if c["metrica"] == "preco_medio":
                        x = andamento_preco(c, e["base_precos"], (vivo.get(vid) or (None,) * 4)[3], e) if em_vigor else e
                        res = x["resultado"]
                        precos.append((res, x.get("delta"), x.get("aumento_pedido")))
                    else:
                        res = vivo.get(vid, (None,))[0] if em_vigor else e["resultado"]
                    pares[vid] = (res, e["alvo"])
                produtos = k.produtos(c)
                classes = [estado["vendedores"][vid].get("classe") for vid in visiveis]
                cartoes.append({
                    "id": c["id"], "nome": c["nome"], "rotulo": c["rotulo"], "descricao": c["descricao"],
                    "inicio": c["inicio"].isoformat(), "fim": c["fim"].isoformat(), "situacao": estado["situacao"],
                    "prazo": prazo(c, hoje), "vendedores": len(visiveis), "total_vendedores": len(c["vendedores"]),
                    "no_alvo": sum(1 for x in classes if x == "ok") if encerrada else None,
                    "com_resultado": sum(1 for x in classes if x not in (None, "sem_dados")) if encerrada else None,
                    "indicador": desc, "unidade": desc["unidade"], "alvo_tipo": c["alvo_tipo"],
                    "meta_padrao": c["meta_padrao"], "base_periodo": c["base_periodo"], "provisorio": estado["provisorio"],
                    "encerrada_em": c["encerrada_em"], "aviso": aviso,
                    "base_pendente": any(estado["vendedores"][vid]["base_pendente"] for vid in visiveis),
                    "criada_por_nome": c["criada_por_nome"], "premiacoes": c["premiacoes"],
                    # encerrada: quantos ganharam alguma faixa e o total em R$ (o resultado provisório também)
                    **(total_premios(c["premiacoes"], [estado["vendedores"][vid].get("premio") for vid in visiveis])
                       if encerrada else {}),
                    **(pct_da_campanha(desc, pares.values(), precos) if estado["situacao"] != "planejada"
                       else {"meta_pct": None, "com_meta": 0}),
                    **({"produtos": produtos} if produtos else {}),
                })
                if not em_vigor:
                    continue
                for vid in visiveis:  # os cards dos vendedores mostram só as campanhas em vigor
                    res, alvo = pares[vid]
                    e = estado["vendedores"][vid]
                    etiquetas[vid].append({"id": c["id"], "rotulo": c["rotulo"], "situacao": "em_vigor",
                                           "fim": c["fim"].isoformat(), "resultado": _redondo(res),
                                           "alvo": _redondo(alvo), "pct": _redondo(_pct(res, alvo)),
                                           "base_pendente": e["base_pendente"],
                                           **({"base_precos": e["base_precos"], "precos": (vivo.get(vid) or (None,) * 4)[3],
                                               "alvos": {str(p): m for p, m in alvos_preco(c, e).items()}}
                                              if produtos else {})})
            saida["acoes"] = _em_ordem(cartoes)

            # os quadrados: a equipe do acesso e quem está numa campanha que ainda corre
            grade = sorted(vid for vid in time if ids is None or vid in ids)
            extras = {vid for c in acoes if situacao(c, hoje) != "encerrada" for vid in (v["id"] for v in c["vendedores"])
                      if vid not in time and (ids is None or vid in ids)}
            por_id = {v["id"]: v for v in catalogo}
            nomes = k.nomes([vid for vid in (*grade, *extras) if vid not in por_id])
            vendedores = []
            for vid in [*grade, *sorted(extras)]:
                info = por_id.get(vid)
                nome = info["nome"] if info else nomes.get(vid, (f"Vendedor {vid}",))[0]
                equipe = info["equipe"] if info else k.regras.grupo_vendedor(vid)
                lista = _em_ordem(etiquetas.get(vid, []))
                vendedores.append({"id": vid, "nome": nome, "equipe": equipe, "inativo": bool(info and info["inativo"]),
                                   "acoes": lista, "em_vigor": len(lista)})
            vendedores.sort(key=lambda v: _chave(v["nome"]))
            saida["vendedores"] = vendedores
        return saida

    def desempenho(self, usuario: dict, escopo, regiao: str | None = None, periodo: str | None = None) -> dict:
        """O painel de desempenho da região (bi/desempenho.py): o período escolhido (último dia fechado, a semana
        anterior ou hoje) e o mês de cada vendedor da equipe do mês, só os do acesso de quem vê."""
        saida = {"regiao": None, "regioes": [], "hoje": self.hoje().isoformat(),
                 "data_ref": self.calc.cache.info.get("data_ref"), "copia": self.calc.cache.info.get("banco_copia"),
                 "periodos": [{"chave": c, "rotulo": r} for c, r in PERIODOS_DESEMPENHO.items()],
                 "aviso": None, "vendedores": [], "avisos": []}
        try:
            k = self._contas()
        except SemDados as e:
            saida["aviso"] = str(e)
            return saida
        with k:
            ids = self.ids(escopo)
            saida["regioes"], regiao = self._regiao_do_acesso(k, ids, regiao)
            if regiao is None:
                saida["aviso"] = "nenhum vendedor no seu acesso; fale com o administrador"
                return saida
            saida["regiao"] = regiao
            per = periodo_desempenho(periodo, self.hoje(), k.cal, regiao)
            mes = per["fim"].replace(day=1)
            time = self._time(k, regiao, {mes}) or self._time_padrao(k, regiao)
            time = sorted(vid for vid in time if ids is None or vid in ids)
            areas = self._areas()
            nomes = {v["id"]: v["nome"] for v in self._catalogo(k)}
            faltam = [vid for vid in time if vid not in nomes]
            nomes.update({vid: n for vid, (n, _) in k.nomes(faltam).items()})
            chave = ("desempenho", regiao, per["chave"], per["inicio"], per["fim"], tuple(time),
                     json.dumps(sorted(areas.items())))
            painel = k.memo(chave, lambda: Painel(self.calc, k, areas, regiao, EQUIPES_REGIAO[regiao])
                            .montar(per, time, nomes))
            saida.update(painel)
            saida["vendedores"] = sorted(painel["vendedores"], key=lambda v: _chave(v["nome"]))
        return saida

    def desempenho_clientes(self, usuario: dict, escopo, regiao: str | None = None, periodo: str | None = None,
                            lista: str | None = None, vendedor=None) -> dict:
        """A lista de clientes de uma linha do painel de desempenho (Positivação, Atendimentos, Mussarela ou Outras
        linhas; bi/metas_clientes.py do_painel), com a região, o período e a equipe do painel (os vendedores com meta no
        mês, só os do acesso de quem vê). vendedor: um da equipe (vazio = a equipe toda)."""
        if self.listas_clientes is None:
            raise RuntimeError("as listas de clientes não estão ligadas neste painel")
        k = self._contas()  # SemDados (RuntimeError): os dados ainda não chegaram
        with k:
            ids = self.ids(escopo)
            _, regiao = self._regiao_do_acesso(k, ids, regiao)
            if regiao is None:
                raise PermissionError("nenhum vendedor no seu acesso; fale com o administrador")
            per = periodo_desempenho(periodo, self.hoje(), k.cal, regiao)
            mes = per["fim"].replace(day=1)
            time = self._time(k, regiao, {mes}) or self._time_padrao(k, regiao)
            time = sorted(vid for vid in time if ids is None or vid in ids)
            nomes = {v["id"]: v["nome"] for v in self._catalogo(k)}
            faltam = [vid for vid in time if vid not in nomes]
            nomes.update({vid: n for vid, (n, _) in k.nomes(faltam).items()})
            equipe = sorted(({"id": vid, "nome": nomes.get(vid, f"Vendedor {vid}")} for vid in time),
                            key=lambda v: _chave(v["nome"]))
            escolhido = None
            if vendedor not in (None, ""):
                try:
                    escolhido = int(vendedor)
                except (TypeError, ValueError):
                    raise ValueError("vendedor deve ser o código de um vendedor") from None
                if escolhido not in time:
                    raise PermissionError("esse vendedor não está na equipe do painel do seu acesso")
            alvo = [escolhido] if escolhido is not None else time
            painel = Painel(self.calc, k, self._areas(), regiao, EQUIPES_REGIAO[regiao])
            r = self.listas_clientes.do_painel(lista, painel, per, {vid: nomes.get(vid, f"Vendedor {vid}")
                                                                     for vid in alvo})
        return {**r, "regiao": regiao, "periodo": {**per, "inicio": per["inicio"].isoformat(),
                                                    "fim": per["fim"].isoformat()},
                "mes": mes.isoformat(), "equipe": equipe, "vendedor": escolhido,
                "vendedores": [v for v in equipe if v["id"] in alvo],
                "data_ref": self.calc.cache.info.get("data_ref"), "copia": self.calc.cache.info.get("banco_copia")}

    def _regiao_do_acesso(self, k: _Contas, ids, regiao: str | None) -> tuple[list[str], str | None]:
        """(as regiões que a pessoa vê, a pedida ou a primeira delas); None quando ela não vê nenhuma. Levanta
        ValueError para a região que não existe e PermissionError para a que fica fora do acesso."""
        regioes = self.regioes(k, ids)
        if not regioes:
            return regioes, None
        regiao = str(regiao or "").strip().upper() or regioes[0]
        if regiao not in REGIOES:
            raise ValueError(f"região desconhecida: {regiao!r} (use ES ou BA)")
        if regiao not in regioes:
            raise PermissionError(f"seu acesso na Gestão não inclui vendedores da região {regiao}")
        return regioes, regiao

    def evolucao(self, usuario: dict, escopo, regiao: str | None = None, vendedor=None) -> dict:
        """A evolução mensal do painel de desempenho (bi/desempenho.py Painel.evolucao): os últimos 12 meses da equipe
        da região (em cada mês, os vendedores com meta naquele mês, só os do acesso) ou de um vendedor."""
        hoje = self.hoje()
        saida = {"regiao": None, "regioes": [], "hoje": hoje.isoformat(), "data_ref": self.calc.cache.info.get("data_ref"),
                 "aviso": None, "vendedor": None, "vendedores": [], "meses": [], "segmentos": list(SEGMENTOS),
                 "faixas": FAIXAS_DESEMPENHO, "troca": TROCA_DESEMPENHO}
        try:
            k = self._contas()
        except SemDados as e:
            saida["aviso"] = str(e)
            return saida
        with k:
            ids = self.ids(escopo)
            saida["regioes"], regiao = self._regiao_do_acesso(k, ids, regiao)
            if regiao is None:
                saida["aviso"] = "nenhum vendedor no seu acesso; fale com o administrador"
                return saida
            saida["regiao"] = regiao
            atual = hoje.replace(day=1)
            meses = [atual]
            while len(meses) < MESES_EVOLUCAO:
                meses.insert(0, (meses[0] - dt.timedelta(days=1)).replace(day=1))
            no_acesso = (lambda v: ids is None or v in ids)  # noqa: E731
            time_do_mes = {m: sorted(v for v in self._time(k, regiao, {m}) if no_acesso(v)) for m in meses}
            time_atual = time_do_mes[atual] or sorted(v for v in self._time_padrao(k, regiao) if no_acesso(v))
            nomes = {v["id"]: v["nome"] for v in self._catalogo(k)}
            nomes.update({vid: n for vid, (n, _) in k.nomes([v for v in time_atual if v not in nomes]).items()})
            saida["vendedores"] = sorted(({"id": v, "nome": nomes.get(v, f"Vendedor {v}")} for v in time_atual),
                                         key=lambda x: _chave(x["nome"]))
            if vendedor not in (None, ""):
                try:
                    vid = int(vendedor)
                except (TypeError, ValueError):
                    raise ValueError("vendedor deve ser o código de um vendedor") from None
                if not no_acesso(vid):
                    raise PermissionError("seu acesso na Gestão não inclui esse vendedor")
                if regiao_do_grupo(k.regras.grupo_vendedor(vid)) != regiao:
                    raise ValueError(f"o vendedor {vid} não é da região {regiao}")
                nome = nomes.get(vid) or k.nomes([vid]).get(vid, (f"Vendedor {vid}",))[0]
                saida["vendedor"] = {"id": vid, "nome": nome}
                time_do_mes = {m: [vid] for m in meses}
            chave = ("evolucao", regiao, atual, json.dumps({m.isoformat(): v for m, v in time_do_mes.items()}))
            areas = {}  # a evolução não usa os dias de atendimento
            painel = Painel(self.calc, k, areas, regiao, EQUIPES_REGIAO[regiao])
            saida["meses"], saida["avisos"] = k.memo(chave, lambda: (
                painel.evolucao(meses, time_do_mes, self.calc.cache.data_ref()), painel.avisos))
        return saida

    def _dia_util(self, k, regiao: str, de: dt.date) -> dt.date | None:
        """O primeiro dia útil da região a partir de de, no mesmo mês (None se o mês acabou)."""
        d = de
        while d.month == de.month:
            if k.cal.dia(d, regiao)["peso"] > 0:
                return d
            d += dt.timedelta(days=1)
        return None

    def expectativa_do_dia(self, ids, meses) -> dict | None:
        """A meta de venda do dia (a expectativa do painel de desempenho) de cada vendedor, para a página Metas, no
        lugar do "necessário por dia útil": a do primeiro dia útil a partir de hoje, quando o mês de hoje está entre os
        escolhidos. None quando não se aplica (outro mês) ou não dá para calcular agora (sem o detalhe por cliente, sem
        o banco): a página fica com a conta antiga. {vendedor: {"dia", "meta", "meta_mus", "meta_out", ...}}"""
        hoje = self.hoje()
        cache = self.calc.cache
        if hoje.replace(day=1) not in set(meses) or not ids or not cache.pronto() or cache.sem_detalhe:
            return None
        try:
            areas = self._areas()
        except BancoForaDoAr:
            return None
        # Só o cache, as regras e o calendário: a página Metas não espera o recorte da Gestão ser montado.
        regras = self.calc.regras()
        k = SimpleNamespace(cur=None, regras=regras, cal=self.calc.calendario(regras))
        por_regiao: dict[str, list[int]] = defaultdict(list)
        for vid in ids:
            regiao = regiao_do_grupo(regras.grupo_vendedor(vid))
            if regiao:
                por_regiao[regiao].append(vid)
        saida: dict = {}
        for regiao, vids in por_regiao.items():
            dia = self._dia_util(k, regiao, hoje)
            if dia is not None:
                saida.update(Painel(self.calc, k, areas, regiao, EQUIPES_REGIAO[regiao]).expectativa_do_dia(vids, dia))
        return saida

    def _achar_vendedor(self, k: _Contas, vendedor) -> tuple[int, str]:
        """O vendedor pelo código ou por pedaços do nome ("ricardo eu"): (código, nome)."""
        texto = str(vendedor or "").strip()
        if not texto:
            raise ValueError("diga o vendedor: o código ou o nome")
        catalogo = {v["id"]: v["nome"] for v in self._catalogo(k)}
        nomes = self.calc.nomes_vendedores()
        for m in self.calc.metas.dados():
            catalogo.setdefault(m["id_vendedor"], nomes.get(m["id_vendedor"]) or m["vendedor"])
        if texto.isdigit():
            vid = int(texto)
            nome = catalogo.get(vid) or k.nomes([vid]).get(vid, (None,))[0]
            if not nome:
                raise ValueError(f"nenhum vendedor com o código {vid}")
            return vid, nome
        # procura no nome da página e no do ERP ("RICARDO - EU"): "ricardo eu" acha os dois juntos
        erp = dict(self.calc.cache.consulta("SELECT id, nome FROM vendedores"))
        partes = _chave(texto).replace("-", " ").split()

        def palavras(vid, nome):
            return _chave(f"{nome} {erp.get(vid) or ''}").replace("-", " ").split()

        achados = [(vid, nome) for vid, nome in catalogo.items()
                   if all(any(w.startswith(p) for w in palavras(vid, nome)) for p in partes)]
        if not achados:
            raise ValueError(f"nenhum vendedor com {texto!r} no nome")
        if len(achados) > 1:
            lista = "; ".join(f"{vid} {nome}" for vid, nome in sorted(achados))
            raise ValueError(f"mais de um vendedor com {texto!r} no nome: {lista}. Use o código")
        return achados[0]

    def simular(self, vendedor, meta: float | None = None, mes: dt.date | None = None, hoje: dt.date | None = None,
                faturado: float | None = None) -> dict:
        """A simulação da expectativa diária de um vendedor no mês (bi/desempenho.py Painel.simular), para conferir à
        mão: python app.py --simular VENDEDOR --meta 100000."""
        hoje = hoje or self.hoje()
        mes = (mes or hoje).replace(day=1)
        with self._contas() as k:
            vid, nome = self._achar_vendedor(k, vendedor)
            regiao = regiao_do_grupo(k.regras.grupo_vendedor(vid))
            if not regiao:
                raise ValueError(f"o vendedor {nome} não é do ES nem da BA nas Configurações das metas")
            areas = self._areas()
            r = Painel(self.calc, k, areas, regiao, EQUIPES_REGIAO[regiao]).simular(vid, mes, hoje, meta, faturado)
        r["vendedor"].update(nome=nome, regiao=regiao)
        return r

    def _info_vendedor(self, k: _Contas, vid: int) -> dict:
        por_id = {v["id"]: v for v in self._catalogo(k)}
        if vid in por_id:
            v = por_id[vid]
            return {"id": vid, "nome": v["nome"], "equipe": v["equipe"], "regiao": regiao_do_grupo(v["equipe"]),
                    "inativo": v["inativo"]}
        achado = k.nomes([vid]).get(vid)
        if not achado:
            raise NaoEncontrada("vendedor não encontrado")
        grupo = k.regras.grupo_vendedor(vid)
        return {"id": vid, "nome": achado[0], "equipe": grupo, "regiao": regiao_do_grupo(grupo), "inativo": True}

    def _acoes_do_vendedor(self, vid: int) -> list[dict]:
        with self.banco.conexao() as con:
            return self._ler(con, "c.tipo = 'acao' AND (c.id IN (SELECT campanha FROM campanha_vendedores WHERE "
                                  "id_vendedor = %s) OR c.id IN (SELECT campanha FROM gestao_eventos WHERE id_vendedor = %s "
                                  "AND campanha IS NOT NULL))", [vid, vid])

    def historico(self, usuario: dict, escopo, vid) -> dict:
        """O histórico interno do vendedor: as observações, cada campanha lançada (com a base e o alvo dele), as parciais
        de cada semana e o resultado (o congelado e, até os dados passarem do fim, o provisório)."""
        try:
            vid = int(vid)
        except (TypeError, ValueError):
            raise NaoEncontrada("vendedor não encontrado") from None
        hoje = self.hoje()
        with self._contas() as k:
            ids = self.ids(escopo)
            if ids is not None and vid not in ids:
                raise NaoEncontrada("vendedor fora do seu acesso na Gestão")
            vendedor = self._info_vendedor(k, vid)
            acoes = self._acoes_do_vendedor(vid)
            if self._pendencias(k, acoes):
                acoes = self._acoes_do_vendedor(vid)
            with self.banco.conexao() as con:
                guardados = con.execute(
                    "SELECT id, campanha, tipo, texto, dados, criada_em, criada_por_nome FROM gestao_eventos "
                    "WHERE id_vendedor = %s ORDER BY criada_em, id", [vid]).fetchall()
            eventos, info_acoes = [], {}
            ultimo_resultado: dict[int, dict] = {}
            for id_, camp, tipo, texto, dados, quando, autor in guardados:
                dados = dados or {}
                dia = quando.astimezone().date()
                if tipo == "lancada" and dados.get("inicio"):
                    dia = min(dia, dt.date.fromisoformat(dados["inicio"]))
                if tipo == "resultado" and dados.get("fim"):  # entra no dia seguinte ao fim (ou ao encerrar antes)
                    dia = min(dia, dt.date.fromisoformat(dados["fim"]) + dt.timedelta(days=1))
                e = {"id": id_, "tipo": tipo, "acao": camp, "data": dia.isoformat(), "texto": texto, "autor": autor,
                     "criada_em": hora(quando), "dados": dados}
                eventos.append(e)
                if tipo == "resultado":
                    e["atual"] = False  # só o último resultado de uma campanha que não voltou a correr leva os botões
                    ultimo_resultado[camp] = e
            for c in acoes:
                desc = k.descritor(c)
                estado = self._estado(k, c, hoje, desc)
                participa = next((v for v in c["vendedores"] if v["id"] == vid), None)
                info_acoes[c["id"]] = {
                    "id": c["id"], "nome": c["nome"], "rotulo": c["rotulo"], "indicador": desc, "unidade": desc["unidade"],
                    "situacao": estado["situacao"], "inicio": c["inicio"].isoformat(), "fim": c["fim"].isoformat(),
                    "base_periodo": c["base_periodo"],
                    "base_inicio": c["base_inicio"].isoformat() if c["base_inicio"] else None,
                    "base_fim": c["base_fim"].isoformat() if c["base_fim"] else None,
                    "vendedores": len(c["vendedores"]), "arquivada": c["arquivada"], "congelado": estado["congelado"],
                    "provisorio": estado["provisorio"], "alvo_tipo": c["alvo_tipo"], "meta_padrao": c["meta_padrao"],
                    "participa": participa is not None, "aviso": estado["aviso"], "premiacoes": c["premiacoes"],
                    **({"produtos": produtos} if (produtos := k.produtos(c)) else {}),
                }
                if participa is None:
                    continue
                if estado["congelado"]:
                    semanas = [{"semana": p["semana"], "ate": p["ate"], "valor": p["valor"]} for p in participa["parciais"] or []]
                elif c["inicio"] <= k.data_ref and not c["arquivada"]:
                    base_precos = estado["vendedores"][vid].get("base_precos")
                    try:
                        semanas = [{"semana": p["semana"], "ate": p["ate"].isoformat(),
                                    "valor": _redondo(valor_vendedor(c, p["valores"].get(vid), base_precos, participa))}
                                   for p in self._parciais(k, c, [v["id"] for v in c["vendedores"]])]
                    except SemDados:
                        semanas = []
                else:
                    semanas = []
                for p in semanas:
                    dia = dt.date.fromisoformat(p["ate"]) + dt.timedelta(days=1)
                    eventos.append({"id": None, "tipo": "parcial", "acao": c["id"], "data": dia.isoformat(), "texto": "",
                                    "autor": None, "criada_em": None, "dados": p})
                if estado["provisorio"] and not c["arquivada"] and estado["vendedores"][vid]["resultado"] is not None:
                    e = estado["vendedores"][vid]
                    dia = min(hoje, c["fim"] + dt.timedelta(days=1))
                    item = {"id": None, "tipo": "resultado", "acao": c["id"], "data": dia.isoformat(), "texto": "",
                            "autor": None, "criada_em": None, "provisorio": True,
                            "dados": {**self._retrato(c, e["base"], e["alvo"], e.get("base_precos"), participa),
                                      **{x: e[x] for x in ("resultado", "classe", "delta", "delta_pct", "caminho", "precos",
                                                           "aumento_pedido", "premio") if x in e}}}
                    eventos.append(item)
                    ultimo_resultado[c["id"]] = item
            for camp, e in ultimo_resultado.items():
                c_info = info_acoes.get(camp)
                e["atual"] = bool(c_info and c_info["participa"] and not c_info["arquivada"]
                                  and (c_info["congelado"] or e.get("provisorio")))
            # no mesmo dia, pela hora (as parciais abrem o dia; o resultado provisório fecha); empate: lançada antes
            eventos.sort(key=lambda e: (e["data"], e["criada_em"] or ("~" if e["tipo"] == "resultado" else ""),
                                        ORDEM_EVENTO.get(e["tipo"], 9), e["id"] or 0))
        return {"vendedor": vendedor, "eventos": eventos, "acoes": {str(i): a for i, a in info_acoes.items()},
                "em_vigor": sum(1 for a in info_acoes.values() if a["participa"] and a["situacao"] == "em_vigor"),
                "pode_editar": usuario["papel"] == "admin", "data_ref": self.calc.cache.info.get("data_ref"),
                "hoje": hoje.isoformat()}

    def detalhe(self, usuario: dict, escopo, id_, abrir: str | None = "padrao", tipo: str | None = None) -> dict:
        """A campanha com cada vendedor do acesso (base, alvo, resultado e, enquanto corre, a situação pelo ritmo, a
        abertura e a grade de preços), ou o objetivo com o andamento da equipe. tipo: só a campanha ("acao") ou só o
        objetivo (a API pública tem um endereço para cada); None = o que o id for."""
        hoje = self.hoje()
        with self.banco.conexao() as con:
            c = self._uma(con, id_, tipo)
        nome = TIPOS_ITEM[c["tipo"]]
        try:
            k = self._contas()
        except SemDados as e:
            vendedores, equipes = escopo
            if vendedores is not None or equipes is not None:
                raise  # sem os dados não dá para conferir quais vendedores a pessoa vê: ela espera, como no histórico
            return {"item": {**publica(c), "situacao": situacao(c, hoje), "prazo": prazo(c, hoje)}, "linhas": [],
                    "aviso": str(e), "pode_editar": usuario["papel"] == "admin"}
        with k:
            ids = self.ids(escopo)
            if c["tipo"] == "objetivo":
                if c["regiao"] not in self.regioes(k, ids):
                    raise NaoEncontrada("objetivo não encontrado")
                aviso, andamento_, parcial = None, None, None
                try:
                    andamento_, parcial = self._objetivo(k, c, ids, self._time_padrao(k, c["regiao"]))
                except SemDados as e:
                    aviso = str(e)
                return {"item": {**publica(c), "situacao": situacao(c, hoje), "prazo": prazo(c, hoje), "parcial": parcial},
                        "andamento": andamento_, "aviso": aviso, "pode_editar": usuario["papel"] == "admin",
                        "data_ref": k.data_ref.isoformat()}
            if not self._visivel(c, ids):
                raise NaoEncontrada(f"{nome} não encontrada")
            if self._pendencias(k, [c]):
                with self.banco.conexao() as con:
                    c = self._uma(con, c["id"])
            desc = k.descritor(c)
            estado = self._estado(k, c, hoje, desc)
            preco = c["metrica"] == "preco_medio"
            a, aviso = None, estado["aviso"]
            if not estado["congelado"] and c["inicio"] <= k.data_ref:
                escala = 100 if desc["meta_em_pct"] else 1
                camp = {**c, "meta_padrao": 0, "vendedores": [
                    {"id": vid, "meta": (e["alvo"] or 0) * escala, "base_precos": e.get("base_precos"),
                     "alvos_precos": e.get("alvos_precos")}
                    for vid, e in estado["vendedores"].items()]}
                try:
                    areas, _ = k.areas(c)
                    a = calcular(k.cur, camp, k.regras, k.cal, k.data_ref, ids, areas, abrir)
                except SemDados as e:
                    aviso = str(e)
            vivo = {r["id"]: r for r in (a or {}).get("vendedores", [])}
            visiveis = [vid for vid in estado["vendedores"] if ids is None or vid in ids]
            nomes = k.nomes(visiveis)
            linhas = []
            for vid in visiveis:
                e, r = estado["vendedores"][vid], vivo.get(vid, {})
                nome_v, equipe = nomes.get(vid, (f"Vendedor {vid}", ""))
                if preco:  # o % da meta e a grade de preços: do resultado (congelado ou provisório) ou de agora
                    precos = e["precos"] if "precos" in e else precos_de(r.get("produtos"))
                    p = andamento_preco(c, e.get("base_precos"), precos, e)
                    res, cmp = p["resultado"], {x: p[x] for x in ("classe", "delta", "delta_pct", "caminho")}
                    prods = produtos_preco(c, e.get("base_precos"), precos, e)
                    extra = {"base_precos": e.get("base_precos"), "aumento_pedido": p["aumento_pedido"],
                             "produtos": prods, "ganho": _soma(x["ganho"] for x in prods),
                             "meta_propria": bool(e.get("alvos_precos"))}
                else:
                    res = e["resultado"] if e["resultado"] is not None or estado["congelado"] else r.get("realizado")
                    cmp, extra = comparar(res, e["base"], e["alvo"]), {"produtos": r["produtos"]} if r.get("produtos") else {}
                    if desc["cobertura"]:  # a positivação também em % da base: a de agora (ou a do resultado) e a da base
                        extra.update(da_base=da_base(e["cobertura"]) if "cobertura" in e and (
                                         estado["congelado"] or not r) else r.get("da_base"),
                                     base_da_base=da_base(e["base_cobertura"]))
                linha = {"id": vid, "nome": nome_v, "equipe": NOME_EQUIPE.get(equipe, equipe), "base": e["base"],
                         "base_pendente": e["base_pendente"], "alvo": e["alvo"], "resultado": res,
                         "pct": _redondo(res / e["alvo"]) if res is not None and e["alvo"] else None,
                         "status": r.get("status"), "projecao": r.get("projecao"),
                         "numerador": r.get("numerador"), "denominador": r.get("denominador"), "dias": r.get("dias"),
                         "meses": r.get("meses"), **extra, **cmp}
                if c["premiacoes"]:  # a faixa do resultado (o de agora, enquanto corre) e, nas somas, a do ritmo
                    linha["premio"] = premio_vendedor(c, desc, res, e["base"], e["alvo"], e["base_pendente"])
                    if estado["situacao"] == "em_vigor" and r.get("projecao") is not None:
                        linha["premio_ritmo"] = premio_vendedor(c, desc, r["projecao"], e["base"], e["alvo"],
                                                                e["base_pendente"])
                linhas.append(linha)
            linhas.sort(key=lambda x: (x["pct"] is None, -(x["pct"] or 0), _chave(x["nome"])))
            encerrada = estado["situacao"] == "encerrada"
            total = {"vendedores": len(linhas), "no_alvo": sum(1 for x in linhas if x["classe"] == "ok"),
                     "acima_da_base": sum(1 for x in linhas if x["classe"] in ("ok", "mid")),
                     **({k_: a["total"][k_] for k_ in ("realizado", "numerador", "denominador", "dias", "meses",
                                                        "distintos", "da_base") if a and k_ in a["total"]})}
            if preco:  # os aumentos feitos ÷ os pedidos, somados, como a barra da campanha (também no congelado)
                total["realizado"] = _redondo(progresso_preco_juntos(
                    (x["resultado"], x["delta"], x["aumento_pedido"]) for x in linhas))
                total.update(equipe_preco(c, linhas), classe=classe_preco(
                    total["realizado"], any((x["aumento_pedido"] or 0) > 0 for x in linhas if x["resultado"] is not None)))
            total.update(total_premios(c["premiacoes"], [x.get("premio") for x in linhas]))
            item = {**publica(c), "situacao": estado["situacao"], "prazo": prazo(c, hoje),
                    "congelado": estado["congelado"], "provisorio": estado["provisorio"], "encerrada": encerrada,
                    "vendedores": [{"id": v["id"], "meta": v["meta"], "alvos_precos": v["alvos_precos"]}
                                   for v in c["vendedores"] if ids is None or v["id"] in ids]}
            return {"item": item, "indicador": desc, "unidade": desc["unidade"], "linhas": linhas, "total": total,
                    "abertura": (a or {}).get("abertura"), "produtos": (a or {}).get("produtos") or k.produtos(c),
                    "calendarios": (a or {}).get("calendarios"), "avisos": (a or {}).get("avisos", []),
                    "aviso": aviso, "ocultos": len(estado["vendedores"]) - len(visiveis),
                    "pode_editar": usuario["papel"] == "admin", "data_ref": k.data_ref.isoformat()}

    def criadas_por_rascunho(self, usuario: dict, rascunhos: list[str]) -> dict[str, dict]:
        """{uuid do rascunho: {id, nome, regiao}} dos rascunhos do Assistente que já viraram campanha desta pessoa."""
        uuids = [u for u in (id_valido(r) for r in rascunhos) if u]
        if not uuids:
            return {}
        with self.banco.conexao() as con:
            return {str(r): {"id": i, "nome": n, "regiao": g} for r, i, n, g in con.execute(
                "SELECT rascunho, id, nome, regiao FROM campanhas WHERE rascunho = ANY(%s::uuid[]) AND criada_por = %s",
                [uuids, usuario["id"]])}

    # --- gravação (só o administrador) -------------------------------------------------------
    @staticmethod
    def _so_admin(usuario: dict) -> None:
        if usuario.get("papel") != "admin":
            raise PermissionError("só o administrador lança e muda campanhas, objetivos e observações; quem tem a página "
                                  "acompanha")

    def _validar(self, dados: dict, tipo: str = "acao", antes: dict | None = None) -> dict:
        cur = self._cursor()
        try:
            return validar(dados, cur, self.calc.regras(), None, self._data_ref(), self._inicio_dados(), tipo,
                           self.hoje(), antes)
        finally:
            cur.close()

    def _medir_novas(self, c: dict, ids) -> dict:
        """As bases de uma campanha ainda não gravada (ou que acabou de mudar): sem guardar no recorte."""
        with contextlib.suppress(SemDados), self._contas() as k:
            return self._bases(k, {**c, "id": None}, ids)
        return {}

    def previa_base(self, usuario: dict, dados: dict, ids) -> dict:
        """A base de cada vendedor dos cards e a média deles, para o formulário da campanha (nada é gravado). dados: o
        que a campanha mede, a região, o início, o prazo e o período da base (e o id, na edição); ids: os vendedores
        dos cards (os de outra região ficam fora). As contas ficam guardadas no recorte pela definição."""
        self._so_admin(usuario)
        if not isinstance(dados, dict):
            raise ValueError("a campanha veio inválida")
        try:
            ids = sorted({int(v) for v in _lista(ids, "ids")})
        except (TypeError, ValueError):
            raise ValueError("ids: use os códigos dos vendedores") from None
        if len(ids) > MAX_PREVIA:
            raise ValueError(f"a prévia mede até {MAX_PREVIA} vendedores")
        antes = None
        if dados.get("id") not in (None, ""):
            with self.banco.conexao() as con:
                antes = self._uma(con, dados["id"], "acao")
        with self._contas() as k:
            m = _medida(dados, k.cur, k.regras, k.data_ref, self._inicio_dados(), True, self.hoje(),
                        bool(antes and antes["base_periodo"] is None), previa=True)
            ids = [v for v in ids if k.regras.grupo_vendedor(v) in EQUIPES_REGIAO[m["regiao"]]]
            desc = k.descritor(m)
            chave = json.dumps([m["metrica"], m["parametros"], m["filtros"], m["metas_produto"]], sort_keys=True,
                               default=str)
            c = {**m, "id": f"previa:{chave}", "versao": 0}
            pendente = k.data_ref < m["base_fim"]
            bases, aviso = {}, None
            if not pendente:
                try:
                    bases = self._bases(k, c, ids)
                except SemDados as e:
                    aviso = str(e)
            data_ref = k.data_ref
            produtos = k.produtos(m)
        com_valor = [b[0] for b in bases.values() if b[0] is not None]
        coberturas = {str(v): da_base(b[4]) for v, b in bases.items() if b[4] is not None}
        return {"base_periodo": m["base_periodo"], "base_inicio": m["base_inicio"].isoformat(),
                "base_fim": m["base_fim"].isoformat(), "texto": texto_janela(m["base_periodo"], m["base_inicio"],
                                                                             m["base_fim"]),
                "pendente": pendente, "data_ref": data_ref.isoformat(), "aviso": aviso, "indicador": desc,
                "unidade": desc["unidade"], "vendedores": {str(v): _redondo(b[0]) for v, b in bases.items()},
                "media": _redondo(sum(com_valor) / len(com_valor)) if com_valor else None,
                # positivação: a cobertura (% da base) de cada vendedor na base, ao lado do número de clientes
                **({"coberturas": coberturas} if coberturas else {}),
                # preço médio: o preço de cada produto na base de cada vendedor (a página mostra no lugar do índice)
                **({"produtos": produtos, "precos": {str(v): b[3] for v, b in bases.items()}} if produtos else {})}

    def criar(self, usuario: dict, dados: dict, tipo: str = "acao", rascunho=None) -> dict:
        """Lança a campanha (com a base de cada vendedor, se os dados já cobrem a janela) ou cria o objetivo. rascunho: o
        uuid do rascunho do Assistente; lançar de novo o mesmo rascunho devolve a campanha que já existe."""
        self._so_admin(usuario)
        if rascunho not in (None, "") and not id_valido(rascunho):
            raise ValueError("rascunho inválido")
        rascunho = id_valido(rascunho) if rascunho else None
        d = self._validar(dados, tipo)
        hoje = self.hoje()
        bases = self._medir_novas(d, [v["id"] for v in d["vendedores"]]) if tipo == "acao" else {}
        with self.banco.conexao() as con:
            con.execute("SELECT pg_advisory_xact_lock(%s)", [TRAVA_ACOES])
            if rascunho:
                ja = con.execute("SELECT id, criada_por, regiao FROM campanhas WHERE rascunho = %s", [rascunho]).fetchone()
                if ja:
                    if ja[1] != usuario["id"]:
                        raise ValueError("este rascunho já virou campanha de outra pessoa")
                    return {"id": ja[0], "ja_existia": True, "regiao": ja[2]}
            id_ = con.execute(
                "INSERT INTO campanhas (tipo, nome, rotulo, descricao, regiao, status, inicio, fim, metrica, parametros, "
                "filtros, alvo_tipo, meta_padrao, base_periodo, base_inicio, base_fim, premiacoes, rascunho, criada_por, "
                "criada_por_nome, atualizada_por_nome) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, "
                "%s, %s, %s, %s, %s, %s::jsonb, %s, (SELECT id FROM usuarios WHERE id = %s), %s, %s) RETURNING id",
                [tipo, d["nome"], d["rotulo"], d["descricao"], d["regiao"],
                 "planejada" if hoje < d["inicio"] else "andamento", d["inicio"], d["fim"], d["metrica"],
                 json.dumps(d["parametros"], ensure_ascii=False), json.dumps(d["filtros"], ensure_ascii=False),
                 d["alvo_tipo"], d["meta_padrao"], d["base_periodo"], d["base_inicio"], d["base_fim"],
                 _json(d["premiacoes"]), rascunho, usuario["id"], usuario["nome"], usuario["nome"]]).fetchone()[0]
            self._gravar_produtos(con, id_, d["metas_produto"])
            if tipo == "acao":
                c = {**d, "id": id_}
                desc = descritor(d["metrica"], d["parametros"])
                for v in d["vendedores"]:
                    self._entrar(con, c, desc, v, bases.get(v["id"]), usuario)
        return {"id": id_, "ja_existia": False, "regiao": d["regiao"]}

    def _entrar(self, con, c: dict, desc: dict, v: dict, base: tuple | None, usuario: dict) -> None:
        """Põe o vendedor na campanha (com a base, se já medida) e o evento "campanha lançada" no histórico dele."""
        valor, num, den, precos, cobertura = base or (None,) * 5
        con.execute("INSERT INTO campanha_vendedores (campanha, id_vendedor, meta, alvos_precos, base, base_num, base_den, "
                    "base_precos, base_cobertura, base_em) VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s, %s::jsonb, "
                    "%s::jsonb, CASE WHEN %s THEN now() END)",
                    [c["id"], v["id"], v["meta"], _json(v.get("alvos_precos")), valor, num, den, _json(precos),
                     _json(cobertura), base is not None])
        meta = self._meta_v(c, v)
        alvo = alvo_de(c["alvo_tipo"], desc, valor if base else None, meta)
        self._evento(con, v["id"], c["id"], "lancada",
                     {**self._retrato(c, valor if base else None, alvo, precos, v), "meta": meta,
                      "base_pendente": base is None}, usuario)

    @staticmethod
    def _gravar_produtos(con, id_: int, metas_produto: list[dict]) -> None:
        con.execute("DELETE FROM campanha_produtos WHERE campanha = %s", [id_])
        if metas_produto:
            with con.cursor() as cur:
                cur.executemany("INSERT INTO campanha_produtos (campanha, id_produto, meta) VALUES (%s, %s, %s)",
                                [[id_, p["id"], p["meta"]] for p in metas_produto])

    def atualizar(self, usuario: dict, id_, dados: dict, tipo: str = "acao") -> None:
        """Muda a campanha ou o objetivo. Na campanha: o texto muda sem evento; a meta vira um evento no histórico; a
        janela da base (o início ou o período da base; nas de antes da 012, também o fim) ou o que ela mede (no preço
        médio, também o preço-alvo de um produto) refazem a base de todos; vendedor que entra ganha a base e o evento
        de lançamento, e o que sai fica com o evento de saída. A premiação também vira um evento. Campanha com
        resultado só muda o texto e a premiação (o prazo muda pelo Prorrogar): o prêmio de cada um sai de novo do
        resultado congelado."""
        self._so_admin(usuario)
        if not isinstance(dados, dict):
            raise ValueError("dados inválidos")
        with self.banco.conexao() as con:
            c = self._uma(con, id_, tipo)
        d = self._validar({**dados, "regiao": dados.get("regiao") or c["regiao"]}, tipo, c)
        if d["regiao"] != c["regiao"]:
            raise ValueError("a região não muda: crie outra na outra região")

        def medida(x):  # o que faz a base mudar: a janela dela e o que a campanha mede
            return (x["base_inicio"], x["base_fim"], x["metrica"], x["parametros"], x["filtros"],
                    sorted((p["id"], p["meta"]) for p in x["metas_produto"]))
        mudou_medida = medida(c) != medida(d)
        campos = ("nome", "rotulo", "descricao", "inicio", "fim", "metrica", "parametros", "filtros", "alvo_tipo",
                  "meta_padrao", "base_periodo", "base_inicio", "base_fim", "premiacoes")
        sql = ("UPDATE campanhas SET nome = %s, rotulo = %s, descricao = %s, inicio = %s, fim = %s, metrica = %s, "
               "parametros = %s::jsonb, filtros = %s::jsonb, alvo_tipo = %s, meta_padrao = %s, base_periodo = %s, "
               "base_inicio = %s, base_fim = %s, premiacoes = %s::jsonb, status = CASE WHEN resultado_em IS NOT NULL "
               "THEN status WHEN %s < inicio THEN 'planejada' ELSE 'andamento' END, versao = versao + 1, "
               "atualizada_em = now(), atualizada_por_nome = %s WHERE id = %s")
        valores = [json.dumps(d[x], ensure_ascii=False) if x in ("parametros", "filtros") else
                   _json(d[x]) if x == "premiacoes" else d[x] for x in campos]
        if tipo == "objetivo":
            with self.banco.conexao() as con:
                if not self._travar_versao(con, c):
                    raise ValueError("o objetivo acabou de mudar; abra de novo e repita")
                con.execute(sql, [*valores, self.hoje(), usuario["nome"], c["id"]])
                self._gravar_produtos(con, c["id"], d["metas_produto"])
            return
        antes = {v["id"]: v for v in c["vendedores"]}
        depois = {v["id"]: v for v in d["vendedores"]}
        novos = [v for v in depois if v not in antes]
        saem = [v for v in antes if v not in depois]
        mudou_alvo = ((c["alvo_tipo"], c["meta_padrao"]) != (d["alvo_tipo"], d["meta_padrao"])
                      or any((antes[v]["meta"], antes[v]["alvos_precos"]) != (depois[v]["meta"], depois[v]["alvos_precos"])
                             for v in depois if v in antes))
        if c["resultado_em"] and (mudou_medida or mudou_alvo or novos or saem):
            raise ValueError("a campanha já tem resultado: só o nome, o rótulo, a descrição e a premiação mudam (para "
                             "mudar o prazo, use Prorrogar)")
        nova = {**c, **{x: d[x] for x in (*campos, "metas_produto")},
                "vendedores": [{**antes.get(v, {"id": v, "base": None, "base_em": None}), "meta": depois[v]["meta"],
                                "alvos_precos": depois[v]["alvos_precos"]} for v in sorted(depois)]}
        bases = self._medir_novas(nova, list(depois) if mudou_medida else novos)
        desc = descritor(d["metrica"], d["parametros"])
        mudou = [x for x, sim in (("prazo", (c["inicio"], c["fim"]) != (d["inicio"], d["fim"])),
                                  ("base", medida(c)[:2] != medida(d)[:2]),
                                  ("indicador", medida(c)[2:] != medida(d)[2:]), ("meta", mudou_alvo),
                                  ("premiação", c["premiacoes"] != d["premiacoes"])) if sim]
        with self.banco.conexao() as con:
            if not self._travar_versao(con, c):
                raise ValueError("a campanha acabou de mudar; abra de novo e repita")
            con.execute(sql, [*valores, self.hoje(), usuario["nome"], c["id"]])
            self._gravar_produtos(con, c["id"], d["metas_produto"])
            if mudou_medida:
                con.execute("UPDATE campanha_vendedores SET base = NULL, base_num = NULL, base_den = NULL, "
                            "base_precos = NULL, base_cobertura = NULL, base_em = NULL WHERE campanha = %s", [c["id"]])
            for vid in saem:
                v = antes[vid]
                con.execute("DELETE FROM campanha_vendedores WHERE campanha = %s AND id_vendedor = %s", [c["id"], vid])
                base = v["base"] if v["base_em"] else None
                self._evento(con, vid, c["id"], "removido",
                             self._retrato(c, base, alvo_de(c["alvo_tipo"], desc, base, self._meta_v(c, v)),
                                           v["base_precos"] if v["base_em"] else None, v), usuario)
            for v in nova["vendedores"]:
                vid = v["id"]
                if vid in novos:
                    self._entrar(con, nova, desc, v, bases.get(vid), usuario)
                    continue
                con.execute("UPDATE campanha_vendedores SET meta = %s, alvos_precos = %s::jsonb WHERE campanha = %s "
                            "AND id_vendedor = %s", [v["meta"], _json(v["alvos_precos"]), c["id"], vid])
                if not mudou:
                    continue
                base_antes = antes[vid]["base"] if antes[vid]["base_em"] else None
                base = bases[vid][0] if vid in bases else (None if mudou_medida else base_antes)
                precos = bases[vid][3] if vid in bases else (
                    None if mudou_medida or not antes[vid]["base_em"] else antes[vid]["base_precos"])
                pendente = mudou_medida and vid not in bases
                alvo = alvo_de(d["alvo_tipo"], desc, base, self._meta_v(nova, v))
                self._evento(con, vid, c["id"], "editada", {
                    **self._retrato(nova, base, alvo, precos, v),
                    "mudou": mudou, "base_pendente": pendente, "fim_antes": c["fim"].isoformat(),
                    "base_antes": _redondo(base_antes),
                    "alvo_antes": _redondo(alvo_de(c["alvo_tipo"], descritor(c["metrica"], c["parametros"]), base_antes,
                                                   self._meta_v(c, antes[vid]))),
                    # premiação mudada depois do resultado: o prêmio dele com o resultado congelado
                    **({"premio": self._premio_congelado(nova, desc, antes[vid], base, alvo)}
                       if c["resultado_em"] and "premiação" in mudou else {})}, usuario)
            self._gravar_bases(con, {**nova, "vendedores": nova["vendedores"]}, desc,
                               {vid: b for vid, b in bases.items() if vid not in novos})

    def encerrar(self, usuario: dict, id_) -> None:
        """Encerra a campanha para todos os vendedores dela: o fim vira o último dia com dados e o resultado congela
        na hora. A base continua a mesma (nas de antes da 012, a janela acompanha o novo tamanho e a base é refeita)."""
        self._so_admin(usuario)
        with self.banco.conexao() as con:
            c = self._uma(con, id_, "acao")
        if c["resultado_em"]:
            raise ValueError("a campanha já está encerrada")
        ids = [v["id"] for v in c["vendedores"]]
        with self._contas() as k:
            if k.data_ref < c["inicio"]:
                raise ValueError(f"a campanha começa em {_dm(c['inicio'])} e ainda não tem vendas: para desistir "
                                 "dela, exclua")
            fim = min(c["fim"], k.data_ref)
            nova = {**c, "fim": fim, "id": None}
            refaz = fim != c["fim"] and c["base_periodo"] is None
            if refaz:
                nova["base_inicio"], nova["base_fim"] = janela_base(c["inicio"], fim)
                bases = self._bases(k, nova, ids)
            else:
                bases = self._bases(k, nova, [v["id"] for v in c["vendedores"] if v["base_em"] is None])
            resultado = self._resultado(k, nova, self._precos_base(nova, bases))
        nova["id"] = c["id"]
        if refaz:
            nova["vendedores"] = [{**v, "base": None, "base_precos": None, "base_em": None} for v in c["vendedores"]]
        desc = descritor(c["metrica"], c["parametros"])
        with self.banco.conexao() as con:
            if not self._travar_versao(con, c):
                raise ValueError("a campanha acabou de mudar; abra de novo e repita")
            con.execute("UPDATE campanhas SET fim = %s, base_inicio = %s, base_fim = %s, encerrada_em = now(), "
                        "encerrada_por_nome = %s, versao = versao + 1, atualizada_em = now(), atualizada_por_nome = %s "
                        "WHERE id = %s", [fim, nova["base_inicio"], nova["base_fim"], usuario["nome"], usuario["nome"],
                                          c["id"]])
            for v in c["vendedores"]:
                base_antes = v["base"] if v["base_em"] else None
                base = bases[v["id"]][0] if v["id"] in bases else base_antes
                precos = bases[v["id"]][3] if v["id"] in bases else (v["base_precos"] if v["base_em"] else None)
                self._evento(con, v["id"], c["id"], "encerrada", {
                    **self._retrato(nova, base, alvo_de(c["alvo_tipo"], desc, base, self._meta_v(c, v)), precos, v),
                    "fim_antes": c["fim"].isoformat(), "base_antes": _redondo(base_antes)}, usuario)
            self._gravar_bases(con, nova, desc, bases)
            self._congelar(con, nova, desc, bases, resultado)

    def prorrogar(self, usuario: dict, id_, dias=PRORROGAR) -> None:
        """Estende a campanha para todos os vendedores dela (o padrão: 2 semanas); o resultado volta a correr (e
        congela de novo no fim). A base continua a mesma (nas de antes da 012, a janela acompanha o novo tamanho e a
        base é refeita)."""
        self._so_admin(usuario)
        try:
            dias = int(dias)
        except (TypeError, ValueError):
            raise ValueError("dias deve ser um número inteiro") from None
        if not 1 <= dias <= MAX_DIAS_ACAO:
            raise ValueError(f"prorrogue de 1 a {MAX_DIAS_ACAO} dias")
        with self.banco.conexao() as con:
            c = self._uma(con, id_, "acao")
        fim = c["fim"] + dt.timedelta(days=dias)
        if (fim - c["inicio"]).days >= MAX_DIAS_ACAO:
            raise ValueError(f"a campanha pode durar até {MAX_SEMANAS} semanas")
        refaz = c["base_periodo"] is None  # nas de antes da 012 a janela da base acompanha o prazo
        bi, bf = c["base_inicio"], c["base_fim"]
        if refaz:
            bi, bf = janela_base(c["inicio"], fim)
            _conferir_historico(c["parametros"], bi, self._inicio_dados(),
                                f"a base da campanha prorrogada ({bi:%d/%m/%Y} a {bf:%d/%m/%Y})")
        nova = {**c, "fim": fim, "base_inicio": bi, "base_fim": bf, "resultado_em": None, "encerrada_em": None,
                "vendedores": [{**v, "base": None, "base_precos": None, "base_em": None} if refaz else v
                               for v in c["vendedores"]]}
        bases = self._medir_novas(nova, [v["id"] for v in nova["vendedores"] if v["base_em"] is None])
        desc = descritor(c["metrica"], c["parametros"])
        with self.banco.conexao() as con:
            if not self._travar_versao(con, c):
                raise ValueError("a campanha acabou de mudar; abra de novo e repita")
            con.execute("UPDATE campanhas SET fim = %s, base_inicio = %s, base_fim = %s, encerrada_em = NULL, "
                        "encerrada_por_nome = NULL, resultado_em = NULL, status = CASE WHEN %s < inicio THEN 'planejada' "
                        "ELSE 'andamento' END, versao = versao + 1, atualizada_em = now(), atualizada_por_nome = %s "
                        "WHERE id = %s", [fim, bi, bf, self.hoje(), usuario["nome"], c["id"]])
            con.execute("UPDATE campanha_vendedores SET resultado = NULL, resultado_num = NULL, resultado_den = NULL, "
                        "resultado_precos = NULL, resultado_cobertura = NULL, parciais = NULL"
                        + (", base = NULL, base_num = NULL, base_den = NULL, base_precos = NULL, base_cobertura = NULL, "
                           "base_em = NULL" if refaz else "") + " WHERE campanha = %s", [c["id"]])
            for v in c["vendedores"]:
                base_antes = v["base"] if v["base_em"] else None
                base = bases[v["id"]][0] if v["id"] in bases else (None if refaz else base_antes)
                precos = bases[v["id"]][3] if v["id"] in bases else (
                    None if refaz or not v["base_em"] else v["base_precos"])
                self._evento(con, v["id"], c["id"], "prorrogada", {
                    **self._retrato(nova, base, alvo_de(c["alvo_tipo"], desc, base, self._meta_v(c, v)), precos, v),
                    "dias": dias, "fim_antes": c["fim"].isoformat(), "base_antes": _redondo(base_antes),
                    "alvo_antes": _redondo(alvo_de(c["alvo_tipo"], desc, base_antes, self._meta_v(c, v))),
                    "base_pendente": v["id"] not in bases and (refaz or v["base_em"] is None)}, usuario)
            self._gravar_bases(con, nova, desc, bases)

    def arquivar(self, usuario: dict, id_, arquivada: bool = True) -> None:
        """Tira do quadro (o histórico dos vendedores continua)."""
        self._so_admin(usuario)
        with self.banco.conexao() as con:
            c = self._uma(con, id_, travar=True)
            con.execute("UPDATE campanhas SET arquivada = %s, versao = versao + 1, atualizada_em = now(), "
                        "atualizada_por_nome = %s WHERE id = %s", [bool(arquivada), usuario["nome"], c["id"]])

    def excluir(self, usuario: dict, id_) -> None:
        """Apaga a campanha ou o objetivo (e os eventos da campanha no histórico; as observações ficam)."""
        self._so_admin(usuario)
        with self.banco.conexao() as con:
            c = self._uma(con, id_, travar=True)
            con.execute("DELETE FROM campanhas WHERE id = %s", [c["id"]])

    def anotar(self, usuario: dict, vid, texto) -> dict:
        """Uma observação (combinado, conversa) no histórico do vendedor."""
        self._so_admin(usuario)
        try:
            vid = int(vid)
        except (TypeError, ValueError):
            raise ValueError("código de vendedor inválido") from None
        texto = _texto(texto, "a observação")
        if not texto:
            raise ValueError("escreva a observação")
        with contextlib.suppress(SemDados), self._contas() as k:
            if not k.nomes([vid]):
                raise ValueError(f"vendedor não encontrado: {vid}")
        with self.banco.conexao() as con:
            id_, quando = con.execute(
                "INSERT INTO gestao_eventos (id_vendedor, tipo, texto, criada_por, criada_por_nome) VALUES (%s, 'nota', "
                "%s, (SELECT id FROM usuarios WHERE id = %s), %s) RETURNING id, criada_em",
                [vid, texto, usuario["id"], usuario["nome"]]).fetchone()
        return {"id": id_, "tipo": "nota", "acao": None, "data": quando.astimezone().date().isoformat(), "texto": texto,
                "autor": usuario["nome"], "criada_em": hora(quando), "dados": {}}

    def excluir_nota(self, usuario: dict, id_) -> None:
        self._so_admin(usuario)
        try:
            id_ = int(id_)
        except (TypeError, ValueError):
            raise NaoEncontrada("observação não encontrada") from None
        with self.banco.conexao() as con:
            if not con.execute("DELETE FROM gestao_eventos WHERE id = %s AND tipo = 'nota' RETURNING id", [id_]).fetchone():
                raise NaoEncontrada("observação não encontrada; ela pode ter sido apagada")

    # --- dias de atendimento das áreas (Gestão › Configurar) ---------------------------------
    def _areas_do_cache(self) -> dict[int, dict]:
        """Áreas comerciais dos clientes, com os ativos que contam nas visitas, os vendedores das carteiras e se a
        área é da Bahia (algum cliente ativo dela na carteira de um vendedor da BA ou do Edir)."""
        regras = self.calc.regras()
        cur = self._cursor()
        try:
            return {a: {"nome": n, "clientes": int(t), "ativos": int(at), "vendedores": [x for x in (vs or []) if x][:4],
                        "bahia": any(regiao_do_grupo(regras.grupo_vendedor(v)) == "BA" for v in (ids or []) if v)}
                    for a, n, t, at, vs, ids in cur.execute(
                        "SELECT id_area, any_value(area), COUNT(*), COUNT(*) FILTER (WHERE NOT COALESCE(inativo, false) "
                        "AND NOT contains(upper(COALESCE(cliente, '')), 'PEDIDO BLOQUEADO')), "
                        "list(DISTINCT vendedor_carteira ORDER BY vendedor_carteira) FILTER (WHERE NOT COALESCE(inativo, false)), "
                        "list(DISTINCT id_vendedor_carteira) FILTER (WHERE NOT COALESCE(inativo, false)) "
                        "FROM clientes WHERE id_area IS NOT NULL GROUP BY 1").fetchall()}
        finally:
            cur.close()

    def config_areas(self) -> dict:
        """As áreas para a configuração: as do cache e as da tabela, com os dias (None = pendente) e a sugestão
        tirada do nome."""
        aviso = None
        try:
            cache = self._areas_do_cache()
        except SemDados as e:
            cache, aviso = {}, str(e)
        with self.banco.conexao() as con:
            tabela = {a: (n, list(d), hora(t), q) for a, n, d, t, q in con.execute(
                "SELECT id_area, nome, dias, atualizada_em, atualizada_por_nome FROM areas_atendimento")}
            faturam = {a: (n, {"dias": list(d), "quinzenal": q.isoformat() if q else None,
                               "atualizada_em": hora(t), "atualizada_por_nome": quem})
                       for a, n, d, q, t, quem in con.execute(
                "SELECT id_area, nome, dias, quinzenal, atualizada_em, atualizada_por_nome FROM areas_faturamento")}
        observado = self._faturamento_observado()
        areas = []
        for a in sorted(set(cache) | set(tabela) | set(faturam)):
            info = cache.get(a, {"nome": "", "clientes": 0, "ativos": 0, "vendedores": [], "bahia": False})
            nome_t, dias, quando, quem = tabela.get(a, ("", None, None, None))
            nome_f, fat = faturam.get(a, ("", None))
            nome = info["nome"] or nome_t or nome_f or f"Área {a}"
            areas.append({"id": a, "nome": nome, "dias": dias, "sugestao": dias_do_nome(nome),
                          "bahia": info["bahia"], "faturamento": fat, "faturamento_sugestao": observado.get(a),
                          "clientes": info["clientes"], "ativos": info["ativos"], "vendedores": info["vendedores"],
                          "atualizada_em": quando, "atualizada_por_nome": quem})
        areas.sort(key=lambda x: _chave(x["nome"]))
        return {"areas": areas, "aviso_areas": aviso}

    def _faturamento_observado(self) -> dict[int, dict]:
        """O dia de faturamento que as notas de cada área mostram nas últimas semanas (faturamentos.sugestao): a tela
        de configuração oferece, o administrador confere. Sem o detalhe por cliente nos dados, não há sugestão."""
        cache = self.calc.cache
        if not cache.pronto() or cache.sem_detalhe or not cache.data_ref():
            return {}
        ate = cache.data_ref()
        notas: dict[int, dict] = defaultdict(dict)
        for a, dia, valor in cache.consulta(
                "SELECT d.id_area, i.data, SUM(i.valor) FROM vendas_clientes_itens i JOIN clientes_detalhes d "
                "ON d.id = i.id_cliente WHERE i.tipocliente = 'CLIENTE' AND d.id_area IS NOT NULL AND i.data > ? "
                "AND i.data <= ? GROUP BY 1, 2", [ate - dt.timedelta(weeks=faturamentos.SEMANAS_OBSERVADAS), ate]):
            notas[a][dia] = valor or 0.0
        return {a: s for a, s in ((a, faturamentos.sugestao(n)) for a, n in notas.items()) if s}

    def definir_areas(self, usuario: dict, mudancas: dict, con=None) -> None:
        """{id_area: [dias ISO] | None}: None volta a área para pendente; [] marca como não atendida. Confere tudo
        antes de gravar."""
        if not isinstance(mudancas, dict):
            raise ValueError("areas deve ser um objeto {código da área: dias}")
        novos = {}
        for k, dias in mudancas.items():
            try:
                id_area = int(k)
            except (TypeError, ValueError):
                raise ValueError(f"código de área inválido: {k!r}") from None
            if dias is None:
                novos[id_area] = None
                continue
            try:
                lista = sorted({int(d) for d in _lista(dias, "dias")})
            except (TypeError, ValueError):
                raise ValueError(f"dias da área {id_area}: use números de 1 (segunda) a 7 (domingo)") from None
            if any(not 1 <= d <= 7 for d in lista):
                raise ValueError(f"dias da área {id_area}: use números de 1 (segunda) a 7 (domingo)")
            novos[id_area] = lista
        if not novos:
            return
        try:
            nomes = {a: x["nome"] for a, x in self._areas_do_cache().items()}
        except SemDados:
            nomes = {}
        with (contextlib.nullcontext(con) if con is not None else self.banco.conexao()) as c:
            for id_area, dias in novos.items():
                if dias is None:
                    c.execute("DELETE FROM areas_atendimento WHERE id_area = %s", [id_area])
                else:
                    c.execute(
                        "INSERT INTO areas_atendimento (id_area, nome, dias, atualizada_por_nome) VALUES (%s, %s, "
                        "%s::smallint[], %s) ON CONFLICT (id_area) DO UPDATE SET dias = EXCLUDED.dias, "
                        "nome = CASE WHEN EXCLUDED.nome <> '' THEN EXCLUDED.nome ELSE areas_atendimento.nome END, "
                        "atualizada_em = now(), atualizada_por_nome = EXCLUDED.atualizada_por_nome",
                        [id_area, nomes.get(id_area) or "", dias, usuario["nome"]])

    def definir_faturamento_areas(self, usuario: dict, mudancas: dict, con=None) -> None:
        """{id_area: {"dias": [1 = segunda ... 6 = sábado], "quinzenal": "AAAA-MM-DD" ou None} | None}: None tira o dia
        de faturamento da área (no ritmo das Metas da Bahia ela volta a contar pelos dias úteis). Confere tudo antes
        de gravar."""
        if not isinstance(mudancas, dict):
            raise ValueError("faturamento deve ser um objeto {código da área: {dias, quinzenal}}")
        novos = {}
        for k, regra in mudancas.items():
            try:
                id_area = int(k)
            except (TypeError, ValueError):
                raise ValueError(f"código de área inválido: {k!r}") from None
            if regra is None:
                novos[id_area] = None
                continue
            if not isinstance(regra, dict):
                raise ValueError(f"faturamento da área {id_area}: informe os dias da semana")
            erro = f"faturamento da área {id_area}: use números de 1 (segunda) a 6 (sábado)"
            try:
                dias = sorted({int(d) for d in _lista(regra.get("dias"), "dias")})
            except (TypeError, ValueError):
                raise ValueError(erro) from None
            if any(d not in faturamentos.DIAS_ISO for d in dias):
                raise ValueError(erro)
            if not dias:
                raise ValueError(f"faturamento da área {id_area}: marque ao menos um dia da semana")
            quinzenal = regra.get("quinzenal") or None
            if quinzenal is not None:
                quinzenal = _data(quinzenal, f"referência da área {id_area}")
                if quinzenal.isoweekday() not in faturamentos.DIAS_ISO:
                    raise ValueError(f"data de referência da área {id_area}: escolha um dia em que a área faturou "
                                     "(não um domingo)")
            novos[id_area] = (dias, quinzenal)
        if not novos:
            return
        try:
            nomes = {a: x["nome"] for a, x in self._areas_do_cache().items()}
        except SemDados:
            nomes = {}
        with (contextlib.nullcontext(con) if con is not None else self.banco.conexao()) as c:
            for id_area, regra in novos.items():
                if regra is None:
                    c.execute("DELETE FROM areas_faturamento WHERE id_area = %s", [id_area])
                else:
                    c.execute(
                        "INSERT INTO areas_faturamento (id_area, nome, dias, quinzenal, atualizada_por_nome) VALUES "
                        "(%s, %s, %s::smallint[], %s, %s) ON CONFLICT (id_area) DO UPDATE SET dias = EXCLUDED.dias, "
                        "quinzenal = EXCLUDED.quinzenal, "
                        "nome = CASE WHEN EXCLUDED.nome <> '' THEN EXCLUDED.nome ELSE areas_faturamento.nome END, "
                        "atualizada_em = now(), atualizada_por_nome = EXCLUDED.atualizada_por_nome",
                        [id_area, nomes.get(id_area) or "", regra[0], regra[1], usuario["nome"]])

    # --- Assistente --------------------------------------------------------------------------
    def contexto(self, usuario: dict, escopo) -> "ContextoGestao":
        return ContextoGestao(self, usuario, escopo)


def tipos() -> list[dict]:
    """Os tipos de indicador e os blocos da Personalizada, para o formulário."""
    return [{
        "id": t, "nome": n, "rotulo": ROTULOS.get(t, ""),
        **({"descricao": descritor(t, normalizar(t)[1])["descricao"]} if t != "personalizada" else
           {"descricao": "monte o indicador: o que medir e como"}),
    } for t, n in TIPOS.items()] + [{
        "id": "_blocos", "medidas": [{"id": k, "nome": v, "formas": [f for f in COMBINACOES[k] if f not in ANTIGAS]}
                                     for k, v in MEDIDAS.items()], "meta_em": META_EM,
        "formas": FORMAS, "comparar": COMPARAR, "bases": BASES, "aberturas": ABERTURAS,
        "rotulos": {f"{m}:{f}": r for (m, f), r in ROTULOS_MEDIDA.items()},
    }]


class ContextoGestao:
    """O que as ferramentas de campanhas do Assistente podem fazer, já com quem pergunta e o acesso dela na Gestão."""

    def __init__(self, gestao: Gestao, usuario: dict, escopo):
        self.gestao, self.usuario, self.escopo = gestao, usuario, escopo

    @property
    def admin(self) -> bool:
        return self.usuario["papel"] == "admin"

    def listar(self, texto: str = "", incluir_encerradas: bool = False) -> list[dict]:
        """Campanhas e objetivos que quem pergunta vê (dos vendedores do acesso), das mais novas para as mais antigas."""
        hoje = self.gestao.hoje()
        ids = self.gestao.ids(self.escopo)
        with self.gestao.banco.conexao() as con:
            itens = self.gestao._ler(con, "NOT c.arquivada", [])
        regioes = list(REGIOES)
        if ids is not None:
            with self.gestao._contas() as k:
                regioes = self.gestao.regioes(k, ids)
        itens = [c for c in itens if (self.gestao._visivel(c, ids) if c["tipo"] == "acao" else c["regiao"] in regioes)]
        if not incluir_encerradas:
            itens = [c for c in itens if situacao(c, hoje) != "encerrada"]
        palavras = _chave(texto).split()
        if palavras:
            itens = [c for c in itens if all(p in _chave(f"{c['nome']} {c['rotulo']} {c['descricao']} {c['id']}")
                                             for p in palavras)]
        itens.sort(key=lambda c: c["criada_em"], reverse=True)
        saida = []
        for c in itens[:30]:
            desc = descritor(c["metrica"], c["parametros"])
            saida.append({"id": c["id"], "tipo": TIPOS_ITEM[c["tipo"]], "nome": c["nome"], "regiao": c["regiao"],
                          "situacao": SITUACOES[situacao(c, hoje)], "inicio": c["inicio"].isoformat(),
                          "fim": c["fim"].isoformat(), "indicador": desc["nome"],
                          "meta": texto_alvo(c["alvo_tipo"], c["meta_padrao"], desc) if c["tipo"] == "acao" else
                          f"{_num(c['meta_padrao'], desc)}{'%' if desc['meta_em_pct'] else ''} para a equipe",
                          **({"vendedores": sum(1 for v in c["vendedores"] if ids is None or v["id"] in ids)}
                             if c["tipo"] == "acao" else {}),
                          **({"premiacao": texto_premiacao(c["premiacoes"])} if c["premiacoes"] else {}),
                          "lancada_por": c["criada_por_nome"], "lancada_em": (c["criada_em"] or "")[:10],
                          **({"do_rascunho": c["rascunho"]} if c["rascunho"] else {})})
        return saida

    def andamento(self, id_) -> dict:
        r = self.gestao.detalhe(self.usuario, self.escopo, id_, "padrao")
        item = r["item"]
        ind = r.get("indicador") or item["indicador"]
        base = {
            "item": {k: item[k] for k in ("id", "tipo", "nome", "regiao", "inicio", "fim", "metrica", "parametros",
                                          "filtros", "alvo_tipo", "meta_padrao", "descricao") if k in item},
            "indicador": {k: ind[k] for k in ("nome", "descricao", "formato", "sufixo", "comportamento", "meta_em_pct",
                                              "numerador", "denominador", "base_texto") if ind.get(k)},
            "situacao": SITUACOES[item["situacao"]], "dados_ate": r.get("data_ref"),
            **({"aviso": r["aviso"]} if r.get("aviso") else {}),
        }
        if ind.get("formato") == "pct":
            base["leitura"] = "valores de efetividade/índice/% em fração (0,8 = 80%)"
        if item["tipo"] == "objetivo":
            a = r.get("andamento")
            if a is None:
                raise SemDados(r.get("aviso") or "sem dados de vendas")
            return {**base, "andamento_da_equipe": {k: a.get(k) for k in (
                "realizado", "meta", "pct", "status", "esperado", "projecao", "numerador", "denominador", "dias", "base",
                "vendedores", "situacao") if a.get(k) is not None}}
        if r.get("aviso") and not r["linhas"]:
            raise SemDados(r["aviso"])
        base["janela_da_base"] = {"inicio": item["base_inicio"], "fim": item["base_fim"],
                                  "periodo": texto_janela(item["base_periodo"], dt.date.fromisoformat(item["base_inicio"]),
                                                          dt.date.fromisoformat(item["base_fim"]))}
        base["meta"] = texto_alvo(item["alvo_tipo"], item["meta_padrao"], ind)
        campos = ("id", "nome", "equipe", "base", "alvo", "resultado", "pct", "classe", "delta", "delta_pct", "status",
                  "numerador", "denominador", "dias", "meses", "da_base", "base_da_base", "premio", "premio_ritmo")
        base["vendedores"] = [{("meta" if k == "alvo" else k): x[k] for k in campos if x.get(k) is not None}
                              for x in r["linhas"]]
        base["leitura_classe"] = "ok = meta batida; mid = melhorou sobre a base sem chegar à meta; bad = não passou da base"
        if ind.get("cobertura"):
            base["leitura_da_base"] = (
                "da_base (agora) e base_da_base (na base) = a cobertura: todos os clientes que o vendedor atendeu ÷ os "
                "clientes ativos da carteira dele no início (lista = o dia; quem entra depois não conta nos ativos, "
                "quem sai continua; pode passar de 100%). Num período de mais de 31 dias, a média dos meses (na base "
                "longa, cada mês com os ativos do seu 1º dia). pct em fração. fontes: historico = a lista pelo histórico "
                "da carteira (desde 15/09/2026); planilha = a META CLIENTE da planilha de metas (antes). falta = meses "
                "sem número (o % fica vazio)")
        if item["metrica"] == "preco_medio":  # sem o índice (base e meta): o % da meta e os preços de cada produto
            nomes = {p["id"]: p["nome"] for p in r.get("produtos") or []}
            base["leitura"] = ("resultado e pct = o % da meta (fração): o aumento de preço feito sobre o preço da base ÷ "
                               "o aumento até o preço-alvo, somados em R$ nas quantidades vendidas agora (produto que "
                               "já estava no alvo só conta se cair abaixo dele); aumento_feito e aumento_pedido em R$; "
                               "em produtos, o preço da base, o de agora e o preço-alvo de cada um, em R$ por unidade")
            base["vendedores"] = [{
                **{k: x[k] for k in ("id", "nome", "equipe", "resultado", "pct", "classe", "status", "premio")
                   if x.get(k) is not None},
                "aumento_feito": x.get("delta"), "aumento_pedido": x.get("aumento_pedido"),
                "produtos": [{"produto": nomes.get(p["id"], p["id"]), "base": p["base"], "preco": p["preco"],
                              "preco_alvo": p["meta"], "quantidade": p["quantidade"]} for p in x.get("produtos") or []],
            } for x in r["linhas"]]
            base["leitura_classe"] = "ok = chegou ao preço-alvo; mid = subiu sem chegar; bad = não subiu (ou caiu)"
        base["total"] = r["total"]
        if item.get("premiacoes"):
            base["premiacao"] = {
                "faixas": texto_premiacao(item["premiacoes"]),
                "leitura": ("premio de cada vendedor: faixa = a maior faixa atingida (em %; null = nenhuma), premio e "
                            "valor (R$) dela; pct = o % que decide a faixa, em fração (" + SOBRE[item["premiacoes"]["sobre"]]
                            + "); proxima e falta = a próxima faixa e quanto falta (fração). "
                            + ("Enquanto a campanha corre, é só o previsto com o resultado até agora, nada garantido "
                               "(premio_ritmo: no ritmo atual); vira o final quando o resultado congela. "
                               if item["situacao"] != "encerrada" or item.get("provisorio") else "")
                            + "Em total, premiados e valor_premios (R$) somam os vendedores do acesso")}
        if item.get("provisorio"):
            base["resultado_provisorio"] = "a campanha acabou, mas os dados ainda não passaram do fim: o resultado pode mudar"
        if r.get("ocultos"):
            base["fora_do_acesso"] = r["ocultos"]
        if r.get("avisos"):
            base["avisos"] = r["avisos"]
        if r.get("produtos"):
            base["produtos"] = [{("preco_alvo" if k == "meta" else "preco_da_equipe" if k == "preco" else k): p[k]
                                 for k in ("id", "nome", "unidade", "meta", "preco", "quantidade") if k in p}
                                for p in r["produtos"]]
        if r.get("abertura"):
            ab = r["abertura"]
            base["abertura"] = {"por": ab["rotulo"], "linhas": ab["linhas"][:20], "mais": ab["mais"] + max(0, len(ab["linhas"]) - 20)}
        return base

    def propor(self, dados: dict, equipes: list[str]) -> dict:
        """Confere um rascunho de campanha e devolve com os nomes; não grava (o administrador lança pelo botão)."""
        if not self.admin:
            raise ValueError("só o administrador lança campanhas; quem tem a página acompanha as campanhas dos vendedores do acesso")
        dados = dict(dados)
        equipes = [str(e).strip().upper() for e in equipes or []]
        if any(e not in EQUIPES for e in equipes):
            raise ValueError(f"equipe deve ser {', '.join(EQUIPES)}")
        regiao = str(dados.get("regiao") or "").strip().upper()
        if equipes:  # "todos de BA": os vendedores ativos da equipe (com venda nos últimos 12 meses)
            if regiao in EQUIPES_REGIAO and any(e not in EQUIPES_REGIAO[regiao] for e in equipes):
                raise ValueError(f"a região {regiao} tem as equipes {', '.join(EQUIPES_REGIAO[regiao])}")
            da_equipe = [v["id"] for v in self.gestao.assistente.catalogo_vendedores()
                         if v["equipe"] in equipes and not v["inativo"]]
            if not da_equipe:
                raise ValueError("nenhum vendedor ativo dessas equipes")
            ja = {int(v["id"]) if isinstance(v, dict) else int(v) for v in dados.get("vendedores") or []}
            dados["vendedores"] = [*(dados.get("vendedores") or []), *(v for v in da_equipe if v not in ja)]
        d = self.gestao._validar(dados, "acao")
        cur = self.gestao._cursor()
        try:
            ids_v = [v["id"] for v in d["vendedores"]]
            nomes_v = dict(cur.execute(f"SELECT id_vendedor, vendedor FROM vendedores WHERE id_vendedor IN "
                                       f"({_marcas(ids_v)})", ids_v).fetchall())
            prods = list(dict.fromkeys([*(d["filtros"].get("produtos") or []), *(p["id"] for p in d["metas_produto"])]))
            nomes_p = dict(cur.execute(f"SELECT id_produto, produto FROM produtos WHERE id_produto IN ({_marcas(prods)})",
                                       prods).fetchall()) if prods else {}
            unidade = ""
            if d["parametros"].get("medida") == "volume":
                unidade = (unidades(cur, d["filtros"], self.gestao._data_ref()) or [""])[0]
        finally:
            cur.close()
        ind = descritor(d["metrica"], d["parametros"], unidade)
        metas = {v["id"]: Gestao._meta_v(d, v) for v in d["vendedores"]}
        bases = self.gestao._medir_novas(d, ids_v)  # a prévia da base de cada um, se os dados já cobrem a janela
        return {
            "id": novo_id(), **publica(d), "indicador": ind, "unidade": unidade, "nome_metrica": ind["nome"],
            "texto_alvo": texto_alvo(d["alvo_tipo"], d["meta_padrao"], ind),
            "texto_premiacao": texto_premiacao(d["premiacoes"]),
            "texto_base": texto_janela(d["base_periodo"], d["base_inicio"], d["base_fim"]),
            "bases": {str(v): ({"precos_na_base": {nomes_p.get(int(p), p): x["preco"] for p, x in b[3].items()} or
                                                  "sem venda dos produtos no período da base"}
                               if d["metrica"] == "preco_medio" else
                               {"base": _redondo(b[0]), "alvo": _redondo(alvo_de(d["alvo_tipo"], ind, b[0], metas[v])),
                                **({"base_da_base": da_base(b[4])} if b[4] else {})})
                      for v, b in bases.items()},
            "nomes": {"vendedores": {str(k): v for k, v in nomes_v.items()}, "produtos": {str(k): v for k, v in nomes_p.items()}},
        }
