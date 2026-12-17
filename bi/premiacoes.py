"""Premiações (página Premiações): quanto cada vendedor e cada supervisor ganha no mês e a comissão dos vendedores.

Geral — regras e números padrão: as regras das três abas (Vendedores, Supervisores e Comissão) ficam na tabela regras
(nome "premiacoes"), são editadas em Premiações › Configurar e valem para todos os meses: mudar uma regra recalcula
também os meses que já passaram. Enquanto ninguém salva nada, valem os padrões do código. Neste texto, "padrão" é o
número de fábrica, que pode ter sido trocado em Configurar (o quadro "Como ... é calculada" de cada aba mostra os
números em vigor), e "fixo no código" é o que não muda pela tela.

Geral — quem não aparece, o "hoje" da página e Final × Prevista: vendedor marcado como "Oculto" em Metas › Configurar
não entra em nenhuma das três abas, a não ser no resumo dos terceirizados e PJ da Comissão, que tem a lista própria. O
"hoje" das contas é o dia em que os dados foram extraídos do ERP, e não o "dados
até" que a página mostra, que é o último dia com venda. O mês aparece como Final quando o dia da extração já passou do
último dia do mês; antes disso aparece como Prevista, e os valores ainda mudam.

Geral — meses que dá para escolher: nas abas Vendedores e Supervisores, só os meses em que algum vendedor tem META
CLIENTE maior que zero, entre o início dos dados do painel e o mês dos dados. Na aba Comissão, todos os meses desse
intervalo, com ou sem meta. Sem mês escolhido, abre o mês dos dados ou, se ele não está na lista, o mais recente dela.

Vendedores — quem entra e a conta: uma linha por vendedor com META CLIENTE maior que zero no mês. A meta é a da planilha
METAS.xlsx ou, se houver, a aprovada no painel, que substitui a da planilha para aquele vendedor naquele mês (linhas
repetidas do mesmo vendedor no mês somam). Entram os vendedores de todas as equipes das Metas, menos os marcados
"Oculto"; na coluna Estado, a equipe ES aparece como ES e as outras como BA.
- Atendidos = compradores distintos com venda não cancelada no mês, pelo vendedor da venda. É a mesma conta dos clientes
  da página de Metas: conta qualquer tipo de comprador (cliente, funcionário, fornecedor ou produtor), e devolução não
  tira ninguém da conta.
- % da meta = atendidos ÷ META CLIENTE.
- Prêmio = o valor da maior faixa atingida. As faixas não se somam e, abaixo da primeira, não há prêmio. Padrão: a
  partir de 91% da meta → R$ 200; de 96% → R$ 250; de 100% → R$ 350 (mudam em Configurar › Faixas dos vendedores).
- A faixa é decidida pelo % exato, sem arredondar: 91% exato atinge a faixa de 91%; 90,96% não atinge.

Vendedores — totais e próxima faixa:
- Total da premiação = a soma dos prêmios das linhas.
- Total de atendidos = compradores distintos de todos os vendedores da tabela juntos: quem foi atendido por dois
  vendedores conta uma vez, então o total pode ser menor que a soma das linhas. O % do total é esse total ÷ a soma das
  metas.
- Próxima faixa = quantos atendidos faltam para a faixa seguinte: o menor número inteiro de atendidos que chega ao %
  dela, menos os atendidos até agora (no mínimo 1). Exemplo: meta 2 e 1 atendido; 91% de 2 = 1,82, então precisa de 2:
  falta 1. Na última faixa, a coluna mostra "faixa máxima".

Vendedores — nota histórica (não é regra): a aba refaz a página "Premiacao Vendedores" do Power BI, e as faixas padrão
vieram de lá. O Power BI aplicava a faixa ao % do total; aqui o total é a soma dos prêmios. São informações de quando a
aba foi feita: o código não confere o Power BI.

Supervisores — quem são, variável e pesos: são três quadros, fixos no código, cada um com o seu estado, que não muda:
Marcos (BA), Ronaldo (ES) e Valdirene (ES, a mesma carteira do Ronaldo). O nome, o variável, os pesos, a meta do mix,
as metas de todo mês e o prêmio da inadimplência de cada um mudam em Configurar › Supervisores. Padrão:
- Marcos e Ronaldo: variável de R$ 6.000; pesos: faturamento 30%, positivação 25%, clientes novos 25%, reativação 20%
  e mix 0% (não têm mix);
- Valdirene: variável de R$ 9.000; pesos: faturamento 35%, mix 20%, positivação 15%, clientes novos 15% e reativação
  15%; e só ela tem o prêmio da inadimplência (R$ 450).
Os pesos de cada supervisor somam 100%. A parcela de referência de um indicador = peso × variável. Indicador com peso 0
não aparece no quadro e não paga; o faturamento aparece sempre, porque move a trava e o bônus.

Supervisores — a carteira e o que entra: a carteira é a de HOJE: os clientes cujo vendedor no cadastro é das equipes BA
ou ES (pelas Configurações das metas ou, para vendedor sem configuração, pelo supervisor dele no ERP). Terceiros, o
Edir, contas internas, vendedores marcados "Oculto" e clientes sem vendedor ficam fora. A venda conta na carteira em
que o cliente está hoje, mesmo que outro vendedor tenha vendido. Os números são do estado: os dois supervisores do ES
usam os mesmos. Só entram vendas, devoluções e brindes de tipo CLIENTE (sem funcionário, fornecedor ou produtor). Nos
valores em R$ ficam fora os produtos marcados "Não conta" nas Metas, e valem as equivalências de produto de lá.

Supervisores — faturamento, mix, positivação e clientes novos:
- Faturamento líquido = vendas do mês − devoluções dos motivos que descontam na meta (os de Metas › Configurar, com as
  canceladas tratadas como lá), pela data de entrada da devolução. Brindes não descontam, porque a meta também não
  desconta.
- Mix (exceto mussarela) = o faturamento líquido sem os produtos da lista "Produtos fora do mix" ÷ o faturamento
  líquido, comparado com a meta do mix do supervisor (padrão 55%). A lista é desta página (padrão: a mussarela) e não
  é o grupo Mussarela das Metas. Com faturamento líquido zero ou negativo, o mix fica sem valor e a parcela é R$ 0.
- Positivação = clientes distintos da carteira, de tipo CLIENTE, com venda no mês. É diferente dos Atendidos da aba
  Vendedores, que contam qualquer tipo de comprador, pelo vendedor da venda.
- Ativação de clientes novos = clientes da carteira cadastrados no ERP dentro do mês e que compraram no mesmo mês. Quem
  é cadastrado num mês e só compra no seguinte não conta; quem está inativo hoje conta.

Supervisores — reativação de clientes: clientes da carteira, de tipo CLIENTE, com uma compra no mês feita depois de um
número de dias ou mais sem comprar, contados da compra anterior até essa (padrão: 60 dias, e 60 exatos já contam; muda
em Configurar › Regras dos supervisores › Dias). Cada cliente conta uma vez no mês. Só conta quem já tinha comprado: a
compra anterior é a última venda anterior que está nos dados do painel ou, sem nenhuma, o último título de venda do ERP
emitido antes do início das vendas do painel. Quem nunca comprou não é reativação. Se os títulos a receber ainda não
chegaram do computador da empresa, só as vendas do painel contam, e a página avisa.

Supervisores — metas:
- Faturamento: a soma das METAS FATURAMENTO do mês (planilha ou aprovada no painel) dos vendedores que a página de
  Metas põe no estado; o Edir é outra equipe e fica fora do BA. Positivação: a soma das METAS CLIENTE dos mesmos
  vendedores.
- Clientes novos e reativação: as "Metas de todo mês" do supervisor (padrão: 40 clientes novos e 20 reativações).
- Mix: a meta do mix do supervisor (padrão 55%).
- As metas de faturamento, positivação, clientes novos e reativação podem ser trocadas para um mês em Configurar ›
  Metas dos supervisores. A troca vale só para aquele supervisor naquele mês: o outro do mesmo estado segue com a
  automática.
- Meta 0 ou vazia = sem meta: a parcela fica em R$ 0 e a página avisa. Sem meta de faturamento, a trava zera o prêmio.

Supervisores — faixas de cada indicador: alcance = realizado ÷ meta. Cada indicador paga um % da sua parcela de
referência pela maior faixa atingida, sem interpolação. "A partir de" inclui o valor exato, e o alcance é comparado sem
arredondar: 89,96% não atinge 90% (a tela mostra o alcance arredondado para baixo). Abaixo da primeira faixa, R$ 0.
Padrões (mudam em Configurar › Regras dos supervisores):
- faturamento e mix (as mesmas faixas): a partir de 90% da meta → 30% da parcela; de 100% → 100%;
- positivação, clientes novos e reativação, cada um com as suas faixas (o padrão é igual nos três): a partir de 80% da
  meta → 40% da parcela; de 100% → 100%; de 120% → 150%. Por isso a soma das parcelas pode passar do variável.
Notas de decisão: até 12/11/2026 os três usavam uma escala só ("escala_clientes"); as regras salvas antes copiam essa
escala para os três ao abrir. As regras salvas antes dos regulamentos de nov/2026 (versão 1: cinco indicadores × um
prêmio máximo) também são convertidas ao abrir.

Supervisores — da soma das parcelas ao prêmio: sobre a soma das parcelas conquistadas, nesta ordem. Cada passo é
arredondado ao centavo e o seguinte parte do valor já arredondado (a parcela de referência e cada parcela também).
1. Trava, pelo alcance do faturamento. Padrão: abaixo de 90% da meta, nada; de 90% até menos de 95%, paga metade; a
   partir de 95%, paga tudo.
2. Bônus de superação, sobre o valor depois da trava. Fixo no código: só com o faturamento ACIMA de 100% da meta (100%
   exato não tem). Padrão das faixas: acima de 100% → +2%; a partir de 110% → +5%; de 120% → +7%; de 150% → +10%.
3. Desconto pelo vencido, por último. Vencido = devoluções não canceladas + brindes, com os motivos marcados em
   "Motivos do vencido" (padrão: "Devolução imprópria - vencido" e "Brinde - vencido"). Índice = vencido ÷ vendas do
   mês (as vendas, antes de tirar as devoluções). Padrão: até 0,5% (inclusive), sem desconto; até 1% (inclusive), tira
   5%; acima, tira 10%. Mês com vencido e sem vendas: vale o desconto do "acima". Se os brindes ainda não chegaram do
   computador da empresa, o vencido conta só as devoluções, e a página avisa.

Supervisores — prêmio da inadimplência: no padrão só a Valdirene tem: R$ 450 com a inadimplência em até 0,45%
(inclusive). Liga, desliga e muda para qualquer supervisor em Configurar › Supervisores. Entra por fora, depois de
todos os passos: não passa pela trava (com a trava em metade, é pago inteiro), pelo bônus nem pelo desconto; só não é
pago quando a trava zera o prêmio.
- Inadimplência = títulos de venda a cliente não cancelados, dos clientes da carteira, emitidos na janela de 7 a 2
  meses antes do mês escolhido (6 meses; a janela é fixa no código), ainda não quitados e vencidos há um número de dias
  ou mais (padrão 30), contados do dia da extração dos dados, ÷ o faturamento líquido da carteira nesses 6 meses (a
  mesma conta do faturamento líquido do mês).
- É a inadimplência de hoje: o valor de um mês já fechado muda quando um cliente paga depois.
- Se os títulos a receber ainda não chegaram do computador da empresa, o prêmio não é pago, e a página avisa. Se a
  janela começa antes do início dos dados do painel, o faturamento dos 6 meses fica menor que o real, e a página avisa.

Supervisores — nota histórica (não é regra): os padrões vêm dos regulamentos de nov/2026: a "segunda versão" para
Marcos e Ronaldo e a "nova estrutura" para Valdirene. A janela da inadimplência repete a do Power BI (EOMONTH(-8)+1 a
EOMONTH(-2)). Na reativação, os títulos de venda do ERP vão até 2012. São informações de quando as regras foram feitas:
o código não as confere.

Comissão — quem entra e a comissão das vendas: só os vendedores das equipes BA e ES (pelas Configurações das metas ou,
para vendedor sem configuração, pelo supervisor dele no ERP), menos os da lista Terceirizados e PJ, que vão num resumo à
parte. O Edir, os terceiros fora dessa lista e os marcados "Oculto" ficam fora. A
linha aparece no mês em que o vendedor tem venda, devolução, brinde ou comissão como promotor. Só entram vendas,
devoluções e brindes de tipo CLIENTE. Entram todos os produtos: a lista "Não conta" e as equivalências das Metas não
valem aqui.
- O % é do vendedor para cada produto, na tabela de comissão do ERP (CONFIGCOMISSAOVENDEDOR); para mudar, é no ERP.
- Comissão das vendas = a soma da comissão que o ERP gravou em cada item de venda não cancelada, pelo vendedor da venda
  (o % do dia da venda × o valor do item), então mudar a tabela depois não muda o passado.
- Vendido = só as vendas do próprio vendedor. % médio = comissão das vendas ÷ vendido.

Comissão — descontos e o valor a pagar:
- Devoluções: todas as não canceladas, de todos os motivos, pela data de entrada, do vendedor que está na devolução.
- Brindes: só os dos motivos marcados em "Brindes que descontam da comissão" (padrão: os três de danificado e o de
  vencido), do vendedor que está no brinde.
- Desconto = o valor devolvido (ou do brinde) × o % de HOJE da tabela para o vendedor e o produto (o da última extração
  dos dados). É o de hoje porque a devolução não traz o valor da comissão e às vezes vem com 0%, e o brinde não tem %.
  Produto sem % na tabela não desconta, e a página avisa quanto ficou sem descontar.
- A pagar = comissão das vendas + como promotor − desconto das devoluções − desconto dos brindes. Pode ficar negativo.
- Arredondamento: ao centavo, com o meio centavo para cima, no total de cada vendedor (não item a item), em cada um dos
  quatro valores acima; o A pagar soma os valores já arredondados, e o Total da aba soma as linhas.
- Se os brindes ainda não chegaram do computador da empresa, não há desconto de brindes, e a página avisa.

Comissão — como promotor: o promotor da venda serve para a comissão dividida (quem passa um cliente para a central
continua ganhando, como "SAMIRA - VENDA CALL CENTER", nas vendas que a central faz a esse cliente) e para as promotoras.
- Comissão como promotor = o valor de cada item × o % do promotor gravado nele, nas vendas não canceladas a cliente. O
  valor de comissão de promotor que o ERP grava não é usado (nota de decisão: às vezes vem errado).
- Dela saem as devoluções não canceladas e os brindes dos motivos escolhidos que têm aquele promotor, × o % de hoje do
  promotor para o produto. Produto sem % do promotor na tabela não desconta.
- O ERP não liga o promotor ao vendedor: a ligação fica em Configurar › Comissão › Comissão como promotor. Cada
  promotor vai para um vendedor só (um vendedor pode receber de vários). Promotor sem ligação não entra, e só entra se
  quem recebe é das equipes BA ou ES. Padrão: os promotores "… CALL CENTER" dos vendedores, menos o "ROBSON - VENDAS
  CALL CENTER", que o padrão deixa de fora, e as promotoras Jamille e Michele.
- Promotor ligado a alguém da lista Terceirizados e PJ não entra em lugar nenhum (o resumo deles soma só a comissão das
  vendas): quem vê o resumo recebe um aviso com o valor do mês.
- Na linha do vendedor, Devolvido, Brindes e os dois descontos juntam os dele e os dos promotores ligados a ele.
- Se a comissão de promotor ainda não chegou do computador da empresa, a aba mostra só a das vendas, e a página avisa.

Comissão — terceirizados e PJ: a comissão deles vai num total só, com um resumo por produto (a aba RESUMO COMISSÃO da
planilha do RH), e não por vendedor. Quem entra é a lista de Configurar › Comissão; padrão: os oito do supervisor
TERCEIROS no ERP (Ailton TX, Franquelin Itabela, Robert, Edir, George SSA, ST, Julio ES e Elielton) e os PJ Rubens ES e
Franquelin R13. Entram mesmo se marcados "Oculto" nas Metas; quem está na lista sai da tabela dos vendedores.
- Por produto, nas vendas não canceladas a cliente deles no mês: quantidade, vendido (R$) e a comissão que o ERP gravou
  em cada item (a mesma das vendas dos vendedores). Preço médio = vendido ÷ quantidade.
- Devolvida = a quantidade das devoluções não canceladas de cliente deles, de todos os motivos, pela data da nota (como
  o relatório de devoluções do ERP). Sem as notas no cache, pela data de entrada, e a página avisa.
- Comissão por unidade = comissão ÷ (quantidade − devolvida); "—" quando tudo voltou.
- Total = a soma da comissão das vendas: devoluções e brindes NÃO descontam (decisão do usuário, como na planilha).
- Só os produtos vendidos no mês. A linha de total não tem quantidade nem comissão por unidade (misturaria kg e unidade).
- Arredondamento: cada linha ao centavo; o total soma os valores exatos e arredonda uma vez, como a linha de total do
  relatório do ERP (somar as linhas pode dar um centavo de diferença).
- Quem vê: só quem vê todos os vendedores, porque o resumo soma todos eles. Quem é do supervisor TERCEIROS no ERP,
  vende no mês e não está na lista nem nas equipes BA e ES gera um aviso.

Comissão — filtros de vendedor e de rota (dez/2026): a aba pode ser recortada por vendedores e por rotas (um ou vários
de cada; vários = qualquer um deles); o PDF e o Excel saem com os mesmos filtros (no título e no nome do arquivo; com
três ou mais vendedores, ou duas ou mais rotas, o título diz quantos e o arquivo lista os nomes).
- Vendedores: só as linhas deles, iguais às da tabela completa (os totais somam só eles). Terceirizados e PJ escolhidos
  entram no resumo por produto, que soma só eles (e só para quem vê os terceirizados); só eles escolhidos, a aba mostra só
  esse resumo. A lista tem quem tem linha no mês e os terceirizados e PJ que venderam.
- Rota = a área do cliente no cadastro de HOJE (clientes_detalhes); cliente sem área = "Sem rota no cadastro". Quem
  mudou de rota conta na de agora, também nos meses que passaram. Entram só as vendas, devoluções e brindes dos clientes
  das rotas escolhidas, pelas mesmas regras de cima (cada cliente está numa rota só: as rotas somam sem repetir).
- Comissão das vendas na rota: a comissão gravada vem por dia, vendedor e produto, sem o cliente. Ela é repartida entre
  os clientes daquele dia, vendedor e produto na proporção do valor de cada um. É exata quando o % do vendedor para o
  produto não mudou no meio do dia (nota de decisão: conferido no ERP em 2026-12-08, de jan/24 a nov/26 isso aconteceu
  em 39 combinações de dia, vendedor e produto, nenhuma depois de jun/26; nelas a divisão entre as rotas do dia fica
  aproximada). A soma das rotas sempre fecha com a comissão das vendas do vendedor.
- Com uma rota escolhida, a comissão como promotor (e os descontos dela) fica fora: o cache não tem o cliente das vendas
  com promotor. A página avisa quanto ficou fora.
- Terceirizados e PJ na rota: a quantidade, o vendido e a comissão (repartida como acima) das vendas aos clientes da
  rota, e a devolvida dos clientes da rota (só dos produtos vendidos na rota).
- Os avisos sobre a lista dos terceirizados e os promotores ligados a eles só aparecem sem filtro.

Comissão — quadros por pessoa (dez/2026): em Premiações › Configurar › Acesso por usuário, quem tem a aba Comissão tem
também os quadros dela que vê (QUADROS_COMISSAO; o administrador vê todos):
- "vendedores" = Comissão dos vendedores: os cartões do topo e a tabela de cada vendedor das equipes BA e ES.
- "produtos" = Comissão por produto: o detalhe de um vendedor, com o Como promotor. Só junto da Comissão dos vendedores
  (é o detalhe de uma linha dela); sem ele, a resposta vai sem os produtos e os promotores de cada linha.
- "terceirizados" = Terceirizados e PJ: o resumo à parte. Continua só para quem vê todos os vendedores; sem nenhum outro
  quadro, a aba fica só com ele.
- Sem nenhum quadro que a pessoa possa ver, a aba Comissão some (como a dos supervisores). O PDF, o Excel e as opções
  do filtro de vendedor seguem os quadros. Quem tem o acesso salvo antes dos quadros existirem vê os três.
- O Assistente lê as tabelas de comissão do cache (linha a linha, por vendedor e produto) só de quem vê os três quadros:
  com menos, elas mostrariam o que o quadro tirado esconde.

Comissão — nota histórica (não é regra): a aba não vem do Power BI. O Edir e os terceiros ficavam fora porque, no ERP,
ganham comissão sobre o recebimento, e não sobre a venda. A conta do promotor (valor do item × % gravado) é a do
relatório de comissão do ERP, que o RH paga: em out/26 bateu no centavo para Samira, Ricardo EU, Jamille e Michele. O
resumo dos terceirizados e PJ (dez/2026) bateu produto a produto com a planilha "Comissão Outubro 2026" do RH: o total
dela, R$ 75.799,27, soma os valores do relatório já arredondados a três casas; o do ERP e o do painel é R$ 75.799,24. São
informações de quando a aba foi feita: o código não as confere.

Geral — acesso: as abas, os quadros de supervisor e os quadros da Comissão de cada visualizador ficam em Premiações ›
Configurar › Acesso por usuário (bi/acesso.py, coluna premiacoes); os vendedores dentro deles, na tela Usuários: cada aba mostra só esses
vendedores, e os totais somam só eles. O quadro de um supervisor soma a carteira inteira do estado, então só aparece
para quem vê todos os vendedores (sem lista de "só alguns") e tem a equipe do estado dele; sem nenhum quadro, a aba
Supervisores some. O resumo dos terceirizados e PJ, na aba Comissão, só para quem vê todos os vendedores (sem lista de
vendedores nem de equipes). O administrador vê tudo. O PDF de cada aba (bi/premiacoes_pdf.py) e o Excel da
Comissão (bi/premiacoes_excel.py) saem com o mesmo acesso.
"""
from __future__ import annotations

import calendar
import datetime as dt
import math
import re
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from . import premiacoes_excel, premiacoes_pdf
from .configuracao import RegrasNoBanco
from .metas import Calculadora, nome_bonito, nome_vendedor
from .sugestao import curto_mes, indice, ler_mes, rotulo_mes, texto_mes

ESTADOS = ("BA", "ES")
ABAS = ("vendedores", "supervisores", "comissao")
TITULOS_ABAS = {"vendedores": "Vendedores", "supervisores": "Supervisores", "comissao": "Comissão"}
# Os quadros da aba Comissão que se liberam por pessoa (a ordem é a da página).
QUADROS_COMISSAO = ("vendedores", "produtos", "terceirizados")
TITULOS_QUADROS = {"vendedores": "Comissão dos vendedores", "produtos": "Comissão por produto",
                   "terceirizados": "Terceirizados e PJ"}
SUPERVISORES = ("marcos", "ronaldo", "valdirene")
INDICADORES = ("faturamento", "mix", "positivacao", "novos", "reativacao")
TITULOS = {"faturamento": "Faturamento líquido", "mix": "Mix (exceto mussarela)", "positivacao": "Positivação",
           "novos": "Ativação de clientes novos", "reativacao": "Reativação de clientes"}
ESCALA = {"faturamento": "escala_faturamento", "mix": "escala_faturamento", "positivacao": "escala_positivacao",
          "novos": "escala_novos", "reativacao": "escala_reativacao"}
# As escalas próprias de cada indicador de clientes e o nome delas nas mensagens de erro.
ESCALAS_CLIENTES = {"escala_positivacao": "da escala da positivação", "escala_novos": "da escala dos clientes novos",
                    "escala_reativacao": "da escala da reativação"}
METAS_MES = ("fat", "cli", "novos", "reativacao")  # as metas de um supervisor que dá para trocar num mês
META_DO_INDICADOR = {"faturamento": "fat", "positivacao": "cli", "novos": "novos", "reativacao": "reativacao"}
ROTULOS_META = {"fat": "faturamento", "cli": "clientes (positivação)", "novos": "clientes novos",
                "reativacao": "reativação"}
MAX_FAIXAS = 10
MAX_PROMOTORES = 300  # ligações promotor → vendedor da comissão
# O padrão da ligação promotor (ERP) → vendedor que recebe a comissão como promotor (dez/2026): os "… VENDA CALL CENTER"
# de cada vendedor e as promotoras Jamille e Michele, as linhas de promotor do relatório de comissão do RH.
PROMOTORES_PADRAO = (
    (69, 98),    # JAMILLE PROMOTOR → JAMILLE - PS
    (70, 115),   # MICHELE PROMOTOR → MICHELE - PS
    # 81 ROBSON - VENDAS CALL CENTER fica fora: nunca teve venda, e o código 143 (ROBSON - EU) hoje é "Ricardo +" nas metas
    (82, 124),   # RUBENS ES → RUBENS - ES
    (83, 126),   # RICARDO ES → RICARDO ES
    (84, 132),   # ADRIANA ES → ADRIANA ES
    (85, 138),   # STEPHANIE → STEFANIE - ES
    (86, 119),   # ANTONIO → ANTONIO-ES
    (87, 139),   # GESSIMAR → GESSIMAR - ES
    (88, 128),   # RONALDO → RONALDO - ES
    (89, 149),   # SAMIRA → SAMIRA - ES
    (90, 134),   # ROGÉRIO ES → ROGERIO - ES
    (91, 151),   # JOSE CARLOS → JOSE CARLOS - ES
    (110, 150),  # RICARDO EUNAPOLIS → RICARDO - EU
    (111, 157),  # WALDREY → WALDREY - ES
)
# O padrão dos terceirizados e PJ da comissão (dez/2026): a comissão deles vai num total só, por produto (a aba RESUMO
# COMISSÃO da planilha do RH de out/26, que tem estes dez). Os oito do supervisor TERCEIROS no ERP e dois PJ das equipes
# ES e BA, que saem da lista dos vendedores.
TERCEIRIZADOS_PADRAO = (
    2,    # AILTON - TX
    61,   # FRANQUELIN - ITABELA
    62,   # ROBERT
    85,   # EDIR - PS
    103,  # GEORGE SSA
    105,  # ST
    106,  # JULIO ES
    113,  # FRANQUELINR13 - ITABELA (PJ, equipe BA)
    120,  # ELIELTON
    124,  # RUBENS - ES (PJ, equipe ES)
)
SUPERVISOR_TERCEIROS = "TERCEIROS"  # o supervisor dos terceirizados no ERP: quem é dele e falta na lista gera um aviso
MAX_TERCEIRIZADOS = 300
# Filtro de rota da aba Comissão: a rota é a área do cliente no cadastro de hoje; "sem" = cliente sem área no cadastro.
SEM_ROTA = "sem"
NOME_SEM_ROTA = "Sem rota no cadastro"
JANELA_DE, JANELA_ATE = 7, 2  # inadimplência: meses de emissão, contados para trás a partir do mês escolhido
_EPS = 1e-9


# --- regras da página -----------------------------------------------------------------------
def _supervisor_padrao(id_: str, nome: str, estado: str, variavel: float, pesos: dict,
                       inadimplencia: dict | None = None) -> dict:
    return {"id": id_, "nome": nome, "estado": estado, "variavel": variavel, "pesos": pesos, "meta_mix": 0.55,
            "inadimplencia": inadimplencia, "metas_padrao": {"novos": 40, "reativacao": 20}}


def padrao() -> dict:
    """Vendedores e comissão como no Power BI; supervisores como nos regulamentos de nov/2026."""
    segunda_versao = {"faturamento": 0.30, "mix": 0.0, "positivacao": 0.25, "novos": 0.25, "reativacao": 0.20}
    return {
        "versao": 2,
        "vendedores": {"faixas": [{"min": 0.91, "valor": 200.0}, {"min": 0.96, "valor": 250.0},
                                  {"min": 1.0, "valor": 350.0}]},
        "supervisores": {
            "lista": [
                _supervisor_padrao("marcos", "Marcos", "BA", 6000.0, dict(segunda_versao)),
                _supervisor_padrao("ronaldo", "Ronaldo", "ES", 6000.0, dict(segunda_versao)),
                _supervisor_padrao("valdirene", "Valdirene", "ES", 9000.0,
                                   {"faturamento": 0.35, "mix": 0.20, "positivacao": 0.15, "novos": 0.15,
                                    "reativacao": 0.15},
                                   {"valor": 450.0, "limite": 0.0045}),
            ],
            # % da meta a partir do qual a faixa vale -> % da parcela pago (não há interpolação). O faturamento e o mix
            # usam a mesma; positivação, novos e reativação, cada um a sua (o padrão é igual nas três).
            "escala_faturamento": [{"min": 0.90, "pct": 0.30}, {"min": 1.0, "pct": 1.0}],
            **{k: [{"min": 0.80, "pct": 0.40}, {"min": 1.0, "pct": 1.0}, {"min": 1.20, "pct": 1.50}]
               for k in ESCALAS_CLIENTES},
            "trava": [{"min": 0.90, "pct": 0.50}, {"min": 0.95, "pct": 1.0}],
            "bonus": [{"min": 1.0, "pct": 0.02}, {"min": 1.10, "pct": 0.05}, {"min": 1.20, "pct": 0.07},
                      {"min": 1.50, "pct": 0.10}],
            # vencido ÷ vendas até "ate" -> % do variável mantido; acima da última faixa, "acima"
            "devolucao": {"faixas": [{"ate": 0.005, "pct": 1.0}, {"ate": 0.01, "pct": 0.95}], "acima": 0.90},
            "motivos_vencido": [3, 16],  # "DEVOLUÇÃO IMPRÓPRIA - VENCIDO" e "BRINDE - VENCIDO"
            "produtos_fora_mix": [32, 12551, 12552],  # a mussarela
            "dias_sem_compra": 60,
            "dias_inadimplencia": 30,
            "metas_mes": {},
        },
        # Os brindes que descontam da comissão: "BRINDE - DANIFICADO, PROBLEMA NA PRODUÇÃO", "... NA LOGÍSTICA",
        # "... NO CLIENTE" e "BRINDE - VENCIDO". As devoluções descontam todas. promotores: quem recebe a comissão de
        # cada promotor do ERP. terceirizados: os vendedores cuja comissão vai no total dos terceirizados e PJ.
        "comissao": {"motivos_brindes": [10, 11, 12, 16],
                     "promotores": [{"promotor": p, "vendedor": v} for p, v in PROMOTORES_PADRAO],
                     "terceirizados": sorted(TERCEIRIZADOS_PADRAO)},
    }


def _numero(valor, nome: str, minimo: float = 0.0, maximo: float | None = None) -> float:
    try:
        x = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{nome}: use um número") from None
    if math.isnan(x) or x < minimo or (maximo is not None and x > maximo):
        faixa_ = f"de {minimo:g} a {maximo:g}" if maximo is not None else f"a partir de {minimo:g}"
        raise ValueError(f"{nome}: use um valor {faixa_}")
    return x


def _inteiro(valor, nome: str, minimo: float = 0.0, maximo: float | None = None) -> int:
    n = _numero(valor, nome, minimo, maximo)
    if n != int(n):
        raise ValueError(f"{nome}: use um número inteiro")
    return int(n)


def _fracao(valor, nome: str, maximo: float = 1.0) -> float:
    try:
        x = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{nome}: use um número") from None
    if math.isnan(x) or not 0 <= x <= maximo:
        raise ValueError(f"{nome}: use um valor entre 0% e {maximo * 100:g}%")
    return round(x, 6)


def _inteiros(valores, nome: str) -> list[int]:
    try:
        return sorted({int(v) for v in valores or []})
    except (TypeError, ValueError):
        raise ValueError(f"{nome}: use códigos inteiros") from None


def _faixas(lista, nome: str, pct_max: float, menor: float = 0.0) -> list[dict]:
    """Uma escala {min, pct}: o % da meta a partir do qual a faixa vale e o % pago. Devolve em ordem."""
    saida = []
    for f in lista or []:
        f = f or {}
        saida.append({"min": _fracao(f.get("min"), f"% da meta de uma faixa {nome}", 5.0),
                      "pct": _fracao(f.get("pct"), f"% pago numa faixa {nome}", pct_max)})
    if not saida:
        raise ValueError(f"use ao menos uma faixa {nome}")
    if len(saida) > MAX_FAIXAS:
        raise ValueError(f"use no máximo {MAX_FAIXAS} faixas {nome}")
    saida.sort(key=lambda f: f["min"])
    if len({f["min"] for f in saida}) != len(saida):
        raise ValueError(f"há duas faixas {nome} com o mesmo % da meta")
    if any(f["min"] <= 0 for f in saida):
        raise ValueError(f"o % da meta de cada faixa {nome} precisa ser maior que 0%")
    if any(f["min"] + _EPS < menor for f in saida):
        raise ValueError(f"o % da meta de cada faixa {nome} precisa ser de pelo menos {menor * 100:g}%")
    return saida


def _regra_devolucao(d: dict | None, base: dict) -> dict:
    d = d or {}
    faixas = []
    for f in d.get("faixas", base["faixas"]) or []:
        f = f or {}
        faixas.append({"ate": _fracao(f.get("ate"), "% de vencido de uma faixa do desconto"),
                       "pct": _fracao(f.get("pct"), "% mantido numa faixa do desconto")})
    if len(faixas) > MAX_FAIXAS:
        raise ValueError(f"use no máximo {MAX_FAIXAS} faixas no desconto pelo vencido")
    faixas.sort(key=lambda f: f["ate"])
    if len({f["ate"] for f in faixas}) != len(faixas):
        raise ValueError("há duas faixas do desconto pelo vencido com o mesmo %")
    if any(f["ate"] <= 0 for f in faixas):
        raise ValueError("o % de vencido de cada faixa do desconto precisa ser maior que 0%")
    return {"faixas": faixas,
            "acima": _fracao(d.get("acima", base["acima"]), "% mantido acima da última faixa do desconto")}


def _supervisor(entrada: dict, base: dict) -> dict:
    """Um supervisor da lista; o que não veio fica com o padrão. O estado é sempre o do padrão."""
    nome = " ".join(str(entrada.get("nome", base["nome"]) or "").split())
    if not nome or len(nome) > 60:
        raise ValueError(f"nome do supervisor ({base['nome']}): use de 1 a 60 letras")
    s = {"id": base["id"], "nome": nome, "estado": base["estado"],
         "variavel": round(_numero(entrada.get("variavel", base["variavel"]), f"variável de {nome}", 0, 1e6), 2)}
    pesos = entrada.get("pesos") or {}
    s["pesos"] = {k: _fracao(pesos.get(k, base["pesos"][k]), f"peso de {TITULOS[k].lower()} de {nome}")
                  for k in INDICADORES}
    soma = sum(s["pesos"].values())
    if abs(soma - 1) > 1e-6:
        raise ValueError(f"os pesos de {nome} somam {soma * 100:.4g}%; precisam somar 100%")
    s["meta_mix"] = _fracao(entrada.get("meta_mix", base["meta_mix"]), f"meta do mix de {nome}")
    inad = entrada["inadimplencia"] if "inadimplencia" in entrada else base["inadimplencia"]
    s["inadimplencia"] = None if not inad else {
        "valor": round(_numero(inad.get("valor"), f"prêmio da inadimplência de {nome}", 0, 1e6), 2),
        "limite": _fracao(inad.get("limite"), f"limite da inadimplência de {nome}")}
    metas = entrada.get("metas_padrao") or {}
    s["metas_padrao"] = {}
    for k in ("novos", "reativacao"):
        v = metas.get(k, base["metas_padrao"][k]) if isinstance(metas, dict) else base["metas_padrao"][k]
        s["metas_padrao"][k] = None if v in (None, "") else _inteiro(v, f"meta de {ROTULOS_META[k]} de {nome}")
    return s


def _promotores(lista) -> list[dict]:
    """A ligação promotor → vendedor da comissão: [{promotor, vendedor}] em ordem de promotor, um vendedor por promotor
    (um vendedor pode receber de vários promotores)."""
    if not isinstance(lista, list):
        raise ValueError("ligação dos promotores: use uma lista")
    saida = {}
    for x in lista:
        x = x if isinstance(x, dict) else {}
        p = _inteiro(x.get("promotor"), "código do promotor na ligação dos promotores")
        v = _inteiro(x.get("vendedor"), "código do vendedor na ligação dos promotores")
        if p in saida:
            raise ValueError(f"o promotor {p} está ligado a mais de um vendedor; deixe só um")
        saida[p] = v
    if len(saida) > MAX_PROMOTORES:
        raise ValueError(f"use no máximo {MAX_PROMOTORES} promotores na ligação")
    return [{"promotor": p, "vendedor": v} for p, v in sorted(saida.items())]


def _metas_mes(dados: dict | None, nomes: dict[str, str]) -> dict:
    """{AAAA-MM: {supervisor: {fat, cli, novos, reativacao}}}: as metas trocadas à mão num mês (0 = sem meta)."""
    saida = {}
    for mes, por_sup in (dados or {}).items():
        m = texto_mes(ler_mes(mes))
        lista = {}
        for sid, v in (por_sup or {}).items():
            if sid not in nomes:
                raise ValueError(f"supervisor desconhecido nas metas de {m}: {sid}")
            x = {}
            for k in METAS_MES:
                valor = (v or {}).get(k)
                if valor in (None, ""):
                    continue
                rotulo = f"meta de {ROTULOS_META[k]} de {nomes[sid]} em {m}"
                x[k] = round(_numero(valor, rotulo), 2) if k == "fat" else _inteiro(valor, rotulo)
            if x:
                lista[sid] = x
        if lista:
            saida[m] = lista
    return dict(sorted(saida.items()))


def _de_v1(antigo: dict) -> dict:
    """As regras dos supervisores salvas antes dos regulamentos de nov/2026 (versão 1: um supervisor por estado, cinco
    indicadores × um prêmio máximo) no formato novo. Ficam os nomes (BA → Marcos, ES → Ronaldo), a meta do mix, os
    produtos fora do mix, os dias de atraso da inadimplência e as metas trocadas em cada mês (as do ES valem para os
    dois supervisores do estado); o resto vem do padrão."""
    novo = padrao()["supervisores"]
    antigo = antigo if isinstance(antigo, dict) else {}
    nomes = antigo.get("nomes") or {}
    meta_mix = (antigo.get("mix") or {}).get("meta") or {}
    for s in novo["lista"]:
        if s["id"] != "valdirene" and str(nomes.get(s["estado"]) or "").strip():
            s["nome"] = nomes[s["estado"]]
        if meta_mix.get(s["estado"]) is not None:
            s["meta_mix"] = meta_mix[s["estado"]]
    if antigo.get("produtos_fora_mix") is not None:
        novo["produtos_fora_mix"] = antigo["produtos_fora_mix"]
    dias = (antigo.get("inadimplencia") or {}).get("dias")
    if dias is not None:
        novo["dias_inadimplencia"] = dias
    for mes, por_estado in (antigo.get("ajustes") or {}).items():
        for estado, v in (por_estado or {}).items():
            metas = {k: v[k] for k in ("fat", "cli") if isinstance(v, dict) and v.get(k) not in (None, "")}
            for s in novo["lista"]:
                if s["estado"] == estado and metas:
                    novo["metas_mes"].setdefault(mes, {})[s["id"]] = dict(metas)
    return novo


def _valida(cfg: dict) -> dict:
    """Confere e normaliza as regras vindas da página; levanta ValueError com a explicação."""
    base = padrao()
    ven = cfg.get("vendedores") or base["vendedores"]
    faixas = []
    for f in ven.get("faixas") or []:
        faixas.append({"min": _fracao(f.get("min"), "% mínimo de uma faixa dos vendedores", 5.0),
                       "valor": round(_numero(f.get("valor"), "prêmio de uma faixa dos vendedores"), 2)})
    if not faixas:
        raise ValueError("os vendedores precisam de ao menos uma faixa de premiação")
    if len(faixas) > MAX_FAIXAS:
        raise ValueError(f"use no máximo {MAX_FAIXAS} faixas para os vendedores")
    faixas.sort(key=lambda f: f["min"])
    if len({f["min"] for f in faixas}) != len(faixas):
        raise ValueError("há duas faixas dos vendedores com o mesmo % mínimo")
    if any(f["min"] <= 0 for f in faixas):
        raise ValueError("o % mínimo de cada faixa dos vendedores precisa ser maior que 0%")

    sup_in = cfg.get("supervisores") or {}
    if "lista" not in sup_in:  # salvas antes dos regulamentos de nov/2026 (ou sem a seção)
        sup_in = _de_v1(sup_in)
    sb = base["supervisores"]
    entradas = {}
    for s in sup_in.get("lista") or []:
        sid = (s or {}).get("id")
        if sid not in SUPERVISORES:
            raise ValueError(f"supervisor desconhecido: {sid}")
        if sid in entradas:
            raise ValueError(f"supervisor repetido: {sid}")
        entradas[sid] = s
    lista = [_supervisor(entradas.get(b["id"]) or {}, b) for b in sb["lista"]]
    # Até 12/11/2026 positivação, novos e reativação usavam uma escala só ("escala_clientes"): quem não traz a
    # escala própria fica com uma cópia dela, ou com o padrão.
    antiga = sup_in.get("escala_clientes")
    sup = {
        "lista": lista,
        "escala_faturamento": _faixas(sup_in.get("escala_faturamento", sb["escala_faturamento"]),
                                      "da escala do faturamento e do mix", 5.0),
        **{k: _faixas(sup_in[k] if k in sup_in else antiga if antiga is not None else sb[k], nome, 5.0)
           for k, nome in ESCALAS_CLIENTES.items()},
        "trava": _faixas(sup_in.get("trava", sb["trava"]), "da trava", 1.0),
        "bonus": _faixas(sup_in.get("bonus", sb["bonus"]), "do bônus", 1.0, menor=1.0),
        "devolucao": _regra_devolucao(sup_in.get("devolucao"), sb["devolucao"]),
        "motivos_vencido": _inteiros(sup_in.get("motivos_vencido", sb["motivos_vencido"]), "motivos do vencido"),
        "produtos_fora_mix": _inteiros(sup_in.get("produtos_fora_mix", sb["produtos_fora_mix"]), "produtos fora do mix"),
        "dias_sem_compra": _inteiro(sup_in.get("dias_sem_compra", sb["dias_sem_compra"]),
                                    "dias sem comprar da reativação", 1, 730),
        "dias_inadimplencia": _inteiro(sup_in.get("dias_inadimplencia", sb["dias_inadimplencia"]),
                                       "dias de atraso da inadimplência", 0, 365),
        "metas_mes": _metas_mes(sup_in.get("metas_mes"), {s["id"]: s["nome"] for s in lista}),
    }
    # As versões salvas antes da aba Comissão não têm a seção, as de antes da comissão de promotor (dez/2026) não têm
    # a ligação dos promotores e as de antes dos terceirizados (dez/2026) não têm a lista deles: ficam com o padrão.
    com_in = cfg.get("comissao") or {}
    terceirizados = _inteiros(com_in.get("terceirizados", base["comissao"]["terceirizados"]),
                              "terceirizados e PJ da comissão")
    if len(terceirizados) > MAX_TERCEIRIZADOS:
        raise ValueError(f"use no máximo {MAX_TERCEIRIZADOS} vendedores em terceirizados e PJ")
    comissao = {"motivos_brindes": _inteiros(com_in.get("motivos_brindes", base["comissao"]["motivos_brindes"]),
                                             "motivos dos brindes da comissão"),
                "promotores": _promotores(com_in.get("promotores", base["comissao"]["promotores"])),
                "terceirizados": terceirizados}
    return {"versao": 2, "vendedores": {"faixas": faixas}, "supervisores": sup, "comissao": comissao}


class ConfigPremiacoes(RegrasNoBanco):
    """Regras da página Premiações (tabela regras, nome "premiacoes")."""

    nome = "premiacoes"
    _valida = staticmethod(_valida)

    def _padrao(self) -> dict:
        return padrao()


# --- a conta (funções puras) ---------------------------------------------------------------
def centavos(x: float) -> float:
    """Em centavos, com o meio centavo para cima, como em dinheiro (R$ 94,50 × 3% = 2,835 → 2,84). O round() do Python
    leva o meio ao par e, com a conta em binário (2,8349999…), arredondava esses casos ora para cima, ora para baixo. Antes,
    8 casas tiram só o erro do binário: os valores de verdade têm até 8 (valor com 2 × % com até 4 ÷ 100)."""
    return float(Decimal(repr(round(x, 8))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _div(a: float, b: float) -> float | None:
    return a / b if b else None


def faixa(pct: float | None, faixas: list[dict]) -> dict | None:
    """A maior faixa atingida (pct ≥ min; as faixas não se somam); None = nenhuma."""
    atingidas = [f for f in faixas if pct is not None and pct + _EPS >= f["min"]]
    return max(atingidas, key=lambda f: f["min"]) if atingidas else None


faixa_vendedor = faixa


def proxima_faixa(pct: float | None, faixas: list[dict]) -> dict | None:
    acima = [f for f in faixas if pct is None or pct + _EPS < f["min"]]
    return min(acima, key=lambda f: f["min"]) if acima else None


def clientes_para(meta: float, minimo: float) -> int:
    """Quantos clientes atendidos chegam a `minimo` da meta."""
    return math.ceil(meta * minimo - _EPS)


def alcance(realizado: float | None, meta: float | None) -> float | None:
    """Realizado ÷ meta; None sem meta (ou meta zero)."""
    if realizado is None or not meta or meta <= 0:
        return None
    return realizado / meta


def pct_faixa(alcance_: float | None, faixas: list[dict]) -> float:
    """O % pago pela faixa atingida (escalas e trava); abaixo da primeira, 0."""
    f = faixa(alcance_, faixas)
    return f["pct"] if f else 0.0


def pct_bonus(alcance_fat: float | None, faixas: list[dict]) -> float:
    """O bônus de superação: só com o faturamento ACIMA de 100% da meta (100% exato não tem)."""
    if alcance_fat is None or alcance_fat <= 1 + _EPS:
        return 0.0
    return pct_faixa(alcance_fat, faixas)


def pct_devolucao(indice_: float | None, regra: dict) -> float:
    """O % do variável mantido pelo índice de vencido: o da primeira faixa com o índice até o limite dela (0,5% exato
    fica na faixa de até 0,5%); acima de todas, "acima". Sem índice (vencido sem vendas), "acima"."""
    if indice_ is None:
        return regra["acima"]
    for f in sorted(regra["faixas"], key=lambda f: f["ate"]):
        if indice_ <= f["ate"] + _EPS:
            return f["pct"]
    return regra["acima"]


def adicional_inadimplencia(regra: dict | None, indice_: float | None, trava: float) -> float:
    """O prêmio extra da inadimplência: pago com o índice até o limite, desde que a trava não tenha zerado o variável."""
    if not regra or trava <= 0 or indice_ is None:
        return 0.0
    return regra["valor"] if indice_ <= regra["limite"] + _EPS else 0.0


def conta_supervisor(parcelas: list[float], alcance_fat: float | None, indice_vencido: float | None, regras: dict,
                     adicional: dict | None = None, indice_inad: float | None = None) -> dict:
    """Do conquistado (a soma das parcelas) ao prêmio, na ordem dos regulamentos: trava, bônus, desconto pelo vencido e,
    por fora, o adicional da inadimplência. Cada passo é arredondado ao centavo e o seguinte usa o valor arredondado,
    para a conta mostrada fechar. regras: a seção "supervisores" das regras."""
    conquistado = round(sum(parcelas), 2)
    trava = pct_faixa(alcance_fat, regras["trava"])
    apos_trava = round(conquistado * trava, 2)
    bonus = pct_bonus(alcance_fat, regras["bonus"]) if trava > 0 else 0.0
    apos_bonus = round(apos_trava * (1 + bonus), 2)
    mantido = pct_devolucao(indice_vencido, regras["devolucao"])
    variavel = round(apos_bonus * mantido, 2)
    extra = adicional_inadimplencia(adicional, indice_inad, trava)
    ad = None
    if adicional:
        motivo = ("pago" if extra else "trava" if trava <= 0 else "sem_dados" if indice_inad is None else "acima")
        ad = {"valor_regra": adicional["valor"], "limite": adicional["limite"], "indice": indice_inad,
              "pago": bool(extra), "valor": round(extra, 2), "motivo": motivo}
    return {
        "conquistado": conquistado,
        "trava": {"alcance": alcance_fat, "pct": trava, "valor": apos_trava},
        "bonus": {"pct": bonus, "valor": round(apos_bonus - apos_trava, 2), "total": apos_bonus},
        "devolucao": {"indice": indice_vencido, "pct": mantido, "valor": round(variavel - apos_bonus, 2),
                      "total": variavel},
        "adicional": ad,
        "premio": round(variavel + extra, 2),
    }


def proxima(realizado: float | None, meta: float | None, faixas: list[dict], inteiro: bool) -> dict | None:
    """A faixa seguinte da escala e quanto falta para ela (clientes inteiros ou R$); None na última ou sem meta."""
    a = alcance(realizado, meta)
    if a is None:
        return None
    f = proxima_faixa(a, faixas)
    if not f:
        return None
    falta = clientes_para(meta, f["min"]) - realizado if inteiro else round(meta * f["min"] - realizado, 2)
    return {**f, "falta": max(falta, 1) if inteiro else max(falta, 0.01)}


def janela(i: int) -> tuple[int, int]:
    """Meses (índices) da inadimplência do mês i: de 7 a 2 meses antes (EOMONTH(-8)+1 a EOMONTH(-2) no Power BI)."""
    return i - JANELA_DE, i - JANELA_ATE


def _inicio(i: int) -> dt.date:
    return dt.date(i // 12, i % 12 + 1, 1)


def _fim(i: int) -> dt.date:
    a, m = i // 12, i % 12 + 1
    return dt.date(a, m, calendar.monthrange(a, m)[1])


def _mes(i: int) -> dict:
    return {"valor": texto_mes(i), "rotulo": rotulo_mes(i), "curto": curto_mes(i)}


def _limpar(texto) -> str:
    return " ".join(str(texto or "").replace("\xa0", " ").split())


def _em_lista(itens: list[str]) -> str:
    """"A", "A e B", "A, B e C"."""
    return itens[0] if len(itens) == 1 else f"{', '.join(itens[:-1])} e {itens[-1]}" if itens else ""


_CODIGO_CLIENTE = re.compile(r"\s*\(\s*CLIENTE\s+[\d.,/-]+\s*\)", re.I)


def nome_cliente(nome) -> str:
    """O nome do cadastro sem o código que o ERP põe nele ("BAR DO ZE (CLIENTE 5959)" -> "BAR DO ZE"): quem vê a página
    não usa o código."""
    return _limpar(_CODIGO_CLIENTE.sub(" ", str(nome or ""))) or "Cliente sem nome"


def _reais(v: float) -> str:
    """1234.5 -> "1.234,50" (sem o "R$")."""
    return f"{v:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")


def _partes_filtro(valor) -> list[str]:
    """Os valores de um filtro: uma lista, ou um texto com os códigos separados por vírgula ("124,98")."""
    if valor is None:
        return []
    partes = [str(x) for x in valor] if isinstance(valor, (list, tuple, set)) else str(valor).split(",")
    return [x.strip() for x in partes if x.strip()]


def ler_filtros(vendedor, rota) -> tuple[list[int] | None, list[int | str] | None]:
    """Os filtros da aba Comissão como vêm da página: os códigos dos vendedores e os das rotas (a área do cliente; "sem" =
    sem área no cadastro), um ou vários (separados por vírgula, ou numa lista). Vazio = todos (None). Valor que não é
    código -> ValueError. Devolve as listas sem repetição e em ordem (o "sem" no fim das rotas)."""
    try:
        vendedores = sorted({int(x) for x in _partes_filtro(vendedor)})
    except ValueError:
        raise ValueError("vendedor inválido no filtro") from None
    rotas, sem = set(), False
    for x in _partes_filtro(rota):
        if x == SEM_ROTA:
            sem = True
            continue
        try:
            rotas.add(int(x))
        except ValueError:
            raise ValueError("rota inválida no filtro") from None
    rotas = sorted(rotas) + ([SEM_ROTA] if sem else [])
    return vendedores or None, rotas or None


def _resumo_nomes(nomes: list[str], plural: str, ate: int = 2) -> str:
    """Para os títulos: até `ate` nomes por extenso; mais que isso, quantos são ("4 vendedores")."""
    return " e ".join(nomes) if len(nomes) <= ate else f"{len(nomes)} {plural}"


# --- a página -----------------------------------------------------------------------------
class Premiacoes:
    def __init__(self, calc: Calculadora, config: ConfigPremiacoes, nomes_vendedores):
        """nomes_vendedores: função que devolve {id: nome} (a mesma das Projeções e do Assistente)."""
        self.calc = calc
        self.config = config
        self.nomes = nomes_vendedores

    def hoje(self) -> dt.date:
        """O dia da extração dos dados (o "hoje" da inadimplência, como na Reavaliação de Crédito)."""
        v = self.calc.cache.info.get("extraido_em")
        return dt.datetime.fromisoformat(v).date() if v else dt.date.today()

    def _conferir(self, detalhe: bool = False) -> None:
        cache = self.calc.cache
        if not cache.pronto():
            raise RuntimeError("os dados ainda estão sendo preparados")
        if detalhe and (cache.antigo or cache.sem_detalhe):
            raise RuntimeError("os dados por cliente ainda não chegaram do computador da empresa; esta aba aparece "
                               "depois da próxima atualização")

    @staticmethod
    def estados_supervisor(permitidos: set[int] | None, equipes: set[str] | None) -> list[str]:
        """Os estados cuja premiação dos supervisores o usuário vê: ela soma a carteira inteira do estado, então só quem
        vê todos os vendedores (sem lista de vendedores) e tem a equipe do estado."""
        if permitidos is not None:
            return []
        return [e for e in ESTADOS if equipes is None or e in equipes]

    def supervisores_do_acesso(self, permitidos: set[int] | None, equipes: set[str] | None,
                               supervisores: list[str] | None = None, cfg: dict | None = None) -> list[dict]:
        """Os supervisores (das regras, na ordem delas) cujo quadro o usuário vê: os liberados para ele na configuração da
        página (None = todos) que são de um estado cuja carteira inteira ele vê (estados_supervisor)."""
        estados = self.estados_supervisor(permitidos, equipes)
        lista = (cfg or self.config.atual())["supervisores"]["lista"]
        return [s for s in lista if s["estado"] in estados and (supervisores is None or s["id"] in supervisores)]

    def quadros_do_acesso(self, permitidos: set[int] | None, equipes: set[str] | None,
                          quadros: list[str] | None = None) -> list[str]:
        """Os quadros da aba Comissão que o usuário vê, na ordem da página: os liberados para ele na configuração da página
        (None = todos); a Comissão por produto, só junto da Comissão dos vendedores (é o detalhe de uma linha dela); os
        Terceirizados e PJ, só para quem vê todos os vendedores (ve_terceirizados)."""
        marcados = QUADROS_COMISSAO if quadros is None else quadros
        vistos = [q for q in QUADROS_COMISSAO if q in marcados]
        if "vendedores" not in vistos:
            vistos = [q for q in vistos if q != "produtos"]
        if not self.ve_terceirizados(permitidos, equipes):
            vistos = [q for q in vistos if q != "terceirizados"]
        return vistos

    def abas_do_acesso(self, permitidos: set[int] | None, equipes: set[str] | None, abas: list[str] | None = None,
                       supervisores: list[str] | None = None, cfg: dict | None = None,
                       quadros: list[str] | None = None) -> list[str]:
        """As abas que o usuário vê, na ordem da página: as liberadas para ele na configuração da página (None = todas);
        a dos supervisores, só com o quadro de algum supervisor que ele possa ver; a Comissão, só com algum quadro dela que
        ele possa ver (quadros_do_acesso)."""
        return [a for a in ABAS if (abas is None or a in abas)
                and (a != "supervisores" or self.supervisores_do_acesso(permitidos, equipes, supervisores, cfg))
                and (a != "comissao" or self.quadros_do_acesso(permitidos, equipes, quadros))]

    def meses(self) -> list[int]:
        """Os meses com meta de clientes até o mês dos dados (do mais novo ao mais velho)."""
        cache = self.calc.cache
        ultimo = indice(cache.data_ref())
        primeiro = indice(dt.date.fromisoformat(cache.info.get("inicio") or "2024-01-01"))
        com_meta = {indice(m["mes"]) for m in self.calc.metas.dados() if (m.get("meta_cli") or 0) > 0}
        return sorted((i for i in com_meta if primeiro <= i <= ultimo), reverse=True)

    def meses_dados(self) -> list[int]:
        """Todos os meses com dados, do mês dos dados ao início do cache (a aba Comissão não depende de meta)."""
        cache = self.calc.cache
        primeiro = indice(dt.date.fromisoformat(cache.info.get("inicio") or "2024-01-01"))
        return list(range(indice(cache.data_ref()), primeiro - 1, -1))

    def _escolher_mes(self, mes: str | None, meses: list[int] | None = None,
                      quais: str = "com meta de clientes") -> tuple[int, list[int]]:
        meses = self.meses() if meses is None else meses
        if not meses:
            raise ValueError("não há meses com meta de clientes (aprovada no painel ou da planilha de metas)")
        if not mes:
            atual = indice(self.calc.cache.data_ref())
            return (atual if atual in meses else meses[0]), meses
        i = ler_mes(mes)
        if i not in meses:
            raise ValueError(f"escolha um mês {quais} entre {curto_mes(meses[-1])} e {curto_mes(meses[0])}")
        return i, meses

    def _base(self, aba: str, i: int, meses: list[int], abas: list[str]) -> dict:
        """O que toda aba devolve. abas: as que o usuário vê (abas_do_acesso)."""
        hoje = self.hoje()
        return {
            "aba": aba,
            "abas": abas,
            "mes": _mes(i),
            "meses": [_mes(m) for m in meses],
            "situacao": "final" if hoje > _fim(i) else "prevista",
            "data_ref": self.calc.cache.data_ref().isoformat(),
            "hoje": hoje.isoformat(),
            "avisos": self.calc.avisos(),
        }

    def calcular(self, aba: str | None = None, mes: str | None = None, permitidos: set[int] | None = None,
                 equipes: set[str] | None = None, abas: list[str] | None = None,
                 supervisores: list[str] | None = None, vendedor=None, rota=None,
                 quadros: list[str] | None = None) -> dict:
        """aba: vendedores, supervisores ou comissao (vazio = a primeira que o usuário vê); mes: AAAA-MM (vazio = o mês
        dos dados). permitidos/equipes: os vendedores do acesso (tela Usuários; None = sem limite). abas/supervisores/
        quadros: o que a configuração da página libera para o usuário (bi/acesso.py premiacoes_permitidas e
        quadros_comissao_permitidos; None = tudo). Aba fora do acesso -> PermissionError. vendedor/rota: os filtros da
        aba Comissão (ler_filtros; as outras abas não os usam)."""
        if aba and aba not in ABAS:
            raise ValueError(f"aba desconhecida: {aba}")
        vistas = self.abas_do_acesso(permitidos, equipes, abas, supervisores, quadros=quadros)
        if not vistas:
            raise PermissionError("seu acesso ainda não tem nenhuma aba das Premiações liberada; fale com o "
                                  "administrador")
        aba = aba or vistas[0]
        if aba not in vistas:
            if aba == "supervisores" and (abas is None or aba in abas) and not self.estados_supervisor(permitidos,
                                                                                                        equipes):
                raise PermissionError("a premiação dos supervisores soma a carteira inteira do estado: seu acesso, "
                                      "limitado a alguns vendedores ou equipes, não a inclui")
            if aba == "comissao" and (abas is None or aba in abas):
                raise PermissionError("o quadro Terceirizados e PJ, o único da aba Comissão liberado para você, soma "
                                      "todos os vendedores: seu acesso, limitado a alguns vendedores ou equipes, não o "
                                      "inclui")
            raise PermissionError(f"seu acesso não inclui a aba {TITULOS_ABAS[aba]} das Premiações")
        if aba == "supervisores":
            return self.supervisores(mes, permitidos, equipes, supervisores, vistas)
        if aba == "comissao":
            return self.comissao(mes, permitidos, equipes, vistas, vendedor, rota, quadros)
        return self.vendedores(mes, permitidos, equipes, vistas)

    def pdf(self, aba: str | None = None, mes: str | None = None, permitidos: set[int] | None = None,
            equipes: set[str] | None = None, abas: list[str] | None = None,
            supervisores: list[str] | None = None, vendedor=None, rota=None,
            quadros: list[str] | None = None) -> tuple[bytes, str]:
        """A tabela de uma aba em PDF (bi/premiacoes_pdf.py), com o mesmo acesso e os mesmos filtros de calcular:
        (conteúdo, nome do arquivo). Aba sem nada para mostrar no mês -> ValueError."""
        d = self.calcular(aba, mes, permitidos, equipes, abas, supervisores, vendedor, rota, quadros)
        return premiacoes_pdf.documento(d), premiacoes_pdf.nome_arquivo(d)

    def excel(self, aba: str | None = None, mes: str | None = None, permitidos: set[int] | None = None,
              equipes: set[str] | None = None, abas: list[str] | None = None,
              supervisores: list[str] | None = None, vendedor=None, rota=None,
              quadros: list[str] | None = None) -> tuple[bytes, str]:
        """A aba Comissão em Excel (bi/premiacoes_excel.py), com o mesmo acesso e os mesmos filtros de calcular:
        (conteúdo, nome do arquivo). Só a Comissão tem Excel: outra aba -> ValueError."""
        if (aba or "comissao") != "comissao":
            raise ValueError("só a aba Comissão sai em Excel")
        d = self.calcular("comissao", mes, permitidos, equipes, abas, supervisores, vendedor, rota, quadros)
        return premiacoes_excel.documento(d), premiacoes_excel.nome_arquivo(d)

    # --- vendedores --------------------------------------------------------------------------
    def vendedores(self, mes: str | None = None, permitidos: set[int] | None = None,
                   equipes: set[str] | None = None, abas: list[str] | None = None) -> dict:
        """abas: as que o usuário vê (None = abas_do_acesso só pelos vendedores do acesso)."""
        self._conferir()
        i, meses = self._escolher_mes(mes)
        regras = self.calc.regras()
        faixas = self.config.atual()["vendedores"]["faixas"]
        m = _inicio(i)
        nomes = self.nomes() or {}
        metas: dict[int, dict] = {}
        for r in self.calc.metas.dados():
            vid, meta = r["id_vendedor"], r.get("meta_cli") or 0
            if r["mes"] != m or meta <= 0:
                continue
            grupo = regras.grupo_vendedor(vid)
            if grupo == "OCULTO" or (equipes is not None and grupo not in equipes) \
                    or (permitidos is not None and vid not in permitidos):
                continue
            x = metas.setdefault(vid, {"meta": 0.0, "grupo": grupo, "aprovada": False,
                                       "nome": nomes.get(vid) or nome_vendedor(r["vendedor"]) or f"Vendedor {vid}"})
            x["meta"] += meta
            x["aprovada"] = x["aprovada"] or bool(r.get("aprovada"))
        atendidos, total_atendidos = self.calc._clientes(sorted(metas), [m])
        linhas = []
        for vid, x in metas.items():
            real = atendidos.get(vid, 0)
            pct = _div(real, x["meta"])
            f = faixa_vendedor(pct, faixas)
            prox = proxima_faixa(pct, faixas)
            linhas.append({
                "id": vid, "nome": x["nome"], "equipe": x["grupo"],
                "estado": "ES" if x["grupo"] == "ES" else "BA", "aprovada": x["aprovada"],
                "meta": x["meta"], "atendidos": real, "pct": pct,
                "faixa": f, "premio": f["valor"] if f else 0.0,
                "proxima": {**prox, "faltam": max(clientes_para(x["meta"], prox["min"]) - real, 1)} if prox else None,
            })
        linhas.sort(key=lambda v: v["nome"].upper())
        meta_total = sum(v["meta"] for v in linhas)
        return {
            **self._base("vendedores", i, meses, abas if abas is not None else self.abas_do_acesso(permitidos, equipes)),
            "faixas": faixas,
            "vendedores": linhas,
            "total": {"meta": meta_total, "atendidos": total_atendidos, "pct": _div(total_atendidos, meta_total),
                      "premio": round(sum(v["premio"] for v in linhas), 2), "vendedores": len(linhas),
                      "premiados": sum(1 for v in linhas if v["premio"] > 0)},
        }

    # --- supervisores ------------------------------------------------------------------------
    def _carteiras(self, regras) -> dict[int, str]:
        """{vendedor: estado} dos vendedores que têm clientes na carteira e são de um estado (sem o "ES" de quem não é
        configurado: terceiros e contas internas ficam fora, como nas listas fixas do Power BI)."""
        saida = {}
        for (vid,) in self.calc.cache.consulta("SELECT DISTINCT id_vendedor FROM clientes"):
            estado = regras.grupo_conhecido(vid)
            if estado in ESTADOS:
                saida[vid] = estado
        return saida

    def _por_vendedor(self, sql: str, ids: list[int], params: list) -> list[tuple]:
        """Roda `sql` (com {ids} no lugar da lista de vendedores da carteira, depois dos outros parâmetros) e devolve as
        linhas."""
        if not ids:
            return []
        return self.calc.cache.consulta(sql.format(ids=",".join("?" * len(ids))), [*params, *ids])

    def _movimento(self, regras, ids: list[int], de: dt.date, ate: dt.date, fora_mix: set[int],
                   vencido: set[int], com_brindes: bool = True) -> dict[int, dict]:
        """Por vendedor da carteira, só de cliente e sem os produtos que ficam fora das metas: as vendas, as devoluções
        que descontam na meta (os motivos e as canceladas de Metas › Configurar), a parte de cada uma que fica fora do
        mix (com as equivalências) e o vencido (devoluções não canceladas e brindes com os motivos de `vencido`)."""
        cache = self.calc.cache
        mov: dict[int, dict] = {}

        def x(vid):
            return mov.setdefault(vid, {"vendas": 0.0, "vendas_fora_mix": 0.0, "dev": 0.0, "dev_fora_mix": 0.0,
                                        "dev_vencido": 0.0, "brindes_vencido": 0.0})

        junta = ("FROM {tabela} x JOIN clientes c ON c.id = x.id_cliente WHERE x.tipocliente = 'CLIENTE' "
                 "AND x.data BETWEEN ? AND ? AND c.id_vendedor IN ({{ids}})")
        for vid, pid, valor in self._por_vendedor(
                "SELECT c.id_vendedor, x.id_produto, SUM(x.valor) " + junta.format(tabela="vendas_clientes_itens")
                + " GROUP BY 1, 2", ids, [de, ate]):
            p = regras.produto(pid)
            if regras.grupo_produto(p) == "fora":
                continue
            x(vid)["vendas"] += valor
            if p in fora_mix:
                x(vid)["vendas_fora_mix"] += valor
        for vid, pid, motivo, cancelada, valor in self._por_vendedor(
                "SELECT c.id_vendedor, x.id_produto, x.id_motivo, x.cancelada, SUM(x.valor) "
                + junta.format(tabela="devolucoes_clientes_itens") + " GROUP BY 1, 2, 3, 4", ids, [de, ate]):
            p = regras.produto(pid)
            if regras.grupo_produto(p) == "fora":
                continue
            if motivo in regras.motivos and not (cancelada and regras.ignorar_canceladas):
                x(vid)["dev"] += valor
                if p in fora_mix:
                    x(vid)["dev_fora_mix"] += valor
            if motivo in vencido and not cancelada:
                x(vid)["dev_vencido"] += valor
        if com_brindes and vencido and not cache.sem_brindes:
            for vid, pid, motivo, valor in self._por_vendedor(
                    "SELECT c.id_vendedor, x.id_produto, x.id_motivo, SUM(x.valor) "
                    + junta.format(tabela="brindes_clientes_itens") + " GROUP BY 1, 2, 3", ids, [de, ate]):
                if motivo in vencido and regras.grupo_produto(regras.produto(pid)) != "fora":
                    x(vid)["brindes_vencido"] += valor
        return mov

    def _novos(self, ids: list[int], de: dt.date, ate: dt.date) -> list[tuple]:
        """Os clientes da carteira (pelo vendedor de hoje) cadastrados no ERP no período que compraram no mesmo
        período: (vendedor, cliente, nome, cidade, cadastro, primeira compra, inativo hoje)."""
        return self._por_vendedor(
            "SELECT c.id_vendedor, c.id, c.nome, d.cidade, d.data_cadastro, MIN(v.data), MAX(d.inativo) "
            "FROM clientes c JOIN clientes_detalhes d ON d.id = c.id "
            "JOIN vendas_clientes v ON v.id_cliente = c.id AND v.tipocliente = 'CLIENTE' AND v.data BETWEEN ? AND ? "
            "WHERE d.data_cadastro BETWEEN ? AND ? AND c.id_vendedor IN ({ids}) GROUP BY 1, 2, 3, 4, 5",
            ids, [de, ate, de, ate])

    def _reativacoes(self, ids: list[int], de: dt.date, ate: dt.date, dias: int) -> list[tuple]:
        """Os clientes da carteira (pelo vendedor de hoje) com uma compra no período feita depois de `dias` dias ou mais
        sem comprar, contados da compra anterior até essa. Só conta quem já tinha comprado: a compra anterior é a última
        venda do cache ou, sem nenhuma, o último título de venda do ERP de antes do início das vendas do cache (os
        títulos vão até 2012). Quem nunca comprou não é reativação. (vendedor, cliente, nome, cidade, data da compra,
        dias sem comprar, data da compra anterior)."""
        cache = self.calc.cache
        inicio = dt.date.fromisoformat(cache.info.get("inicio") or "2024-01-01")
        # Sem os títulos no cache (código anterior no computador da empresa), só as vendas do cache contam.
        com_titulos = not cache.sem_credito
        anterior = "COALESCE(g.anterior, a.ultima)" if com_titulos else "g.anterior"
        titulos = ("LEFT JOIN (SELECT id_cliente, MAX(emissao) AS ultima FROM titulos_receber WHERE emissao < ? "
                   "GROUP BY 1) a ON a.id_cliente = g.id_cliente " if com_titulos else "")
        sql = ("WITH v AS (SELECT DISTINCT id_cliente, data FROM vendas_clientes WHERE tipocliente = 'CLIENTE' "
               "AND data <= ? AND id_cliente IN (SELECT id_cliente FROM vendas_clientes "
               "WHERE tipocliente = 'CLIENTE' AND data BETWEEN ? AND ?)), "
               "g AS (SELECT id_cliente, data, lag(data) OVER (PARTITION BY id_cliente ORDER BY data) AS anterior "
               "FROM v) "
               f"SELECT c.id_vendedor, c.id, c.nome, d.cidade, MIN(g.data), MAX(g.data - {anterior}), MAX({anterior}) "
               "FROM g JOIN clientes c ON c.id = g.id_cliente LEFT JOIN clientes_detalhes d ON d.id = c.id "
               + titulos +
               f"WHERE g.data BETWEEN ? AND ? AND g.data - {anterior} >= ? "
               "AND c.id_vendedor IN ({ids}) GROUP BY 1, 2, 3, 4")
        return self._por_vendedor(sql, ids, [ate, de, ate, *([inicio] if com_titulos else []), de, ate, dias])

    def metas_supervisores(self, regras, i: int, cfg: dict | None = None) -> dict[str, dict]:
        """{supervisor: {fat, cli, novos, reativacao, "auto": {...}, "ajustada": {...}}}: faturamento e clientes pela
        soma das metas dos vendedores do estado no mês (o Edir é outro grupo: fica fora do BA), novos e reativação pela
        meta padrão do supervisor, e o ajuste à mão do mês por cima (0 = sem meta)."""
        cfg = cfg or self.config.atual()
        m = _inicio(i)
        soma = {e: {"fat": 0.0, "cli": 0.0} for e in ESTADOS}
        for r in self.calc.metas.dados():
            if r["mes"] != m:
                continue
            estado = regras.grupo_vendedor(r["id_vendedor"])
            if estado in soma:
                soma[estado]["fat"] += r.get("meta_fat") or 0
                soma[estado]["cli"] += r.get("meta_cli") or 0
        sup = cfg["supervisores"]
        ajustes = sup["metas_mes"].get(texto_mes(i), {})
        saida = {}
        for s in sup["lista"]:
            auto = {**soma[s["estado"]], **s["metas_padrao"]}
            aj = ajustes.get(s["id"], {})
            saida[s["id"]] = {**{k: aj.get(k, auto[k]) for k in METAS_MES}, "auto": auto,
                              "ajustada": {k: k in aj for k in METAS_MES}}
        return saida

    def _numeros_estado(self, vids: list[int], dados: dict, nomes: dict[int, str]) -> dict:
        """Os números de um estado (a soma dos vendedores da carteira dele): os mesmos para os supervisores do estado."""
        mov, positivados = dados["mov"], dados["positivados"]
        inadimplente, liquido_6m = dados["inadimplente"], dados["liquido_6m"]
        doestado = set(vids)
        novos = [n for n in dados["novos"] if n[0] in doestado]
        reativados = [r for r in dados["reativados"] if r[0] in doestado]
        soma = lambda k: sum(mov.get(v, {}).get(k, 0.0) for v in vids)  # noqa: E731
        vendas, dev = soma("vendas"), soma("dev")
        liquido = vendas - dev
        liquido_mix = (vendas - soma("vendas_fora_mix")) - (dev - soma("dev_fora_mix"))
        dev_vencido, brindes_vencido = soma("dev_vencido"), soma("brindes_vencido")
        vencido = dev_vencido + brindes_vencido
        liq6 = sum(liquido_6m.get(v, 0.0) for v in vids)
        inad = sum(inadimplente.get(v, 0.0) for v in vids)
        n_novos, n_reat = Counter(n[0] for n in novos), Counter(r[0] for r in reativados)
        por_vendedor = []
        for v in vids:
            mv = mov.get(v, {})
            if not (mv or positivados.get(v) or n_novos[v] or n_reat[v] or inadimplente.get(v)):
                continue
            liq_v = mv.get("vendas", 0.0) - mv.get("dev", 0.0)
            liq_mix_v = liq_v - (mv.get("vendas_fora_mix", 0.0) - mv.get("dev_fora_mix", 0.0))
            por_vendedor.append({
                "id": v, "nome": nomes.get(v) or f"Vendedor {v}", "liquido": liq_v, "pct_mix": _div(liq_mix_v, liq_v),
                "positivacao": positivados.get(v, 0), "novos": n_novos[v], "reativacoes": n_reat[v],
                "vencido": mv.get("dev_vencido", 0.0) + mv.get("brindes_vencido", 0.0),
                "inadimplente": inadimplente.get(v, 0.0),
            })
        por_vendedor.sort(key=lambda r: -r["liquido"])
        lista_novos = sorted(({"nome": nome_cliente(nome), "cidade": _limpar(cidade) or None,
                               "vendedor": nomes.get(vid) or f"Vendedor {vid}", "cadastro": cad.isoformat(),
                               "compra": compra.isoformat(), "inativo": bool(inativo)}
                              for vid, _, nome, cidade, cad, compra, inativo in novos),
                             key=lambda c: (c["cadastro"], c["nome"]))
        lista_reat = sorted(({"nome": nome_cliente(nome), "cidade": _limpar(cidade) or None,
                              "vendedor": nomes.get(vid) or f"Vendedor {vid}", "data": compra.isoformat(),
                              "dias": int(dias), "anterior": anterior.isoformat(),
                              "antes_das_vendas": anterior < dados["inicio"]}
                             for vid, _, nome, cidade, compra, dias, anterior in reativados),
                            key=lambda c: (c["data"], c["nome"]))
        return {
            "vendas": vendas, "devolucoes": dev, "liquido": liquido, "liquido_mix": liquido_mix,
            "pct_mix": _div(liquido_mix, liquido) if liquido > 0 else None,
            "dev_vencido": dev_vencido, "brindes_vencido": brindes_vencido, "vencido": vencido,
            "indice_vencido": _div(vencido, vendas) if vendas > 0 else (0.0 if not vencido else None),
            "positivacao": sum(positivados.get(v, 0) for v in vids),
            "novos": len(lista_novos), "reativacoes": len(lista_reat),
            "liquido_6m": liq6, "inadimplente": inad,
            "indice_inadimplencia": (None if dados["sem_credito"]
                                     else _div(inad, liq6) if liq6 > 0 else (0.0 if not inad else None)),
            "por_vendedor": por_vendedor, "lista_novos": lista_novos, "lista_reativacoes": lista_reat,
        }

    @staticmethod
    def _cartao(s: dict, n: dict, metas: dict, cfg: dict) -> dict:
        """O quadro de um supervisor: as parcelas de cada indicador que ele usa (o faturamento sempre, porque move a
        trava e o bônus) e a conta até o prêmio."""
        realizado = {"faturamento": n["liquido"], "mix": n["pct_mix"], "positivacao": n["positivacao"],
                     "novos": n["novos"], "reativacao": n["reativacoes"]}
        alvo = {"faturamento": metas["fat"], "mix": s["meta_mix"], "positivacao": metas["cli"],
                "novos": metas["novos"], "reativacao": metas["reativacao"]}
        indicadores, parcelas = [], []
        for k in INDICADORES:
            peso = s["pesos"][k]
            if peso <= 0 and k != "faturamento":
                continue
            escala = cfg[ESCALA[k]]
            a = alcance(realizado[k], alvo[k])
            f = faixa(a, escala)
            referencia = round(s["variavel"] * peso, 2)
            parcela = round(referencia * (f["pct"] if f else 0.0), 2)
            parcelas.append(parcela)
            ind = {"id": k, "titulo": TITULOS[k], "peso": peso, "referencia": referencia, "realizado": realizado[k],
                   "meta": alvo[k], "alcance": a, "faixa": f, "pct": f["pct"] if f else 0.0, "parcela": parcela,
                   "sem_meta": not alvo[k], "so_trava": peso <= 0,
                   "proxima": None if k == "mix" else proxima(realizado[k], alvo[k], escala, k != "faturamento")}
            if k in META_DO_INDICADOR:
                chave = META_DO_INDICADOR[k]
                ind.update(meta_auto=metas["auto"][chave], ajustada=metas["ajustada"][chave])
            indicadores.append(ind)
        conta = conta_supervisor(parcelas, indicadores[0]["alcance"], n["indice_vencido"], cfg, s["inadimplencia"],
                                 n["indice_inadimplencia"])
        usa_mix, usa_inad = s["pesos"]["mix"] > 0, bool(s["inadimplencia"])
        contas = {k: n[k] for k in ("vendas", "devolucoes", "liquido", "dev_vencido", "brindes_vencido", "vencido",
                                    "indice_vencido", "positivacao", "novos", "reativacoes")}
        if usa_mix:
            contas.update(liquido_mix=n["liquido_mix"], pct_mix=n["pct_mix"])
        if usa_inad:
            contas.update(liquido_6m=n["liquido_6m"], inadimplente=n["inadimplente"],
                          indice_inadimplencia=n["indice_inadimplencia"])
        return {
            "id": s["id"], "nome": s["nome"], "estado": s["estado"], "variavel": s["variavel"],
            "usa_mix": usa_mix, "usa_inadimplencia": usa_inad,
            "indicadores": indicadores, **conta, "contas": contas,
            "vendedores": n["por_vendedor"],
            "clientes": {"novos": n["lista_novos"], "reativacoes": n["lista_reativacoes"]},
        }

    def supervisores(self, mes: str | None = None, permitidos: set[int] | None = None,
                     equipes: set[str] | None = None, quais: list[str] | None = None,
                     abas: list[str] | None = None) -> dict:
        """quais: os supervisores liberados para o usuário na configuração da página (None = todos); só aparecem os de
        um estado cuja carteira inteira ele vê. abas: as que ele vê (None = abas_do_acesso só pelos vendedores)."""
        if not self.estados_supervisor(permitidos, equipes):
            raise PermissionError("a premiação dos supervisores soma a carteira inteira do estado: seu acesso, limitado "
                                  "a alguns vendedores ou equipes, não a inclui")
        cfg_total = self.config.atual()
        lista = self.supervisores_do_acesso(permitidos, equipes, quais, cfg_total)
        if not lista:
            raise PermissionError("seu acesso não inclui o quadro de nenhum supervisor")
        estados = [e for e in ESTADOS if any(s["estado"] == e for s in lista)]
        self._conferir(detalhe=True)
        cache = self.calc.cache
        i, meses = self._escolher_mes(mes)
        regras = self.calc.regras()
        cfg = cfg_total["supervisores"]
        fora_mix = set(cfg["produtos_fora_mix"]) | {regras.produto(p) for p in cfg["produtos_fora_mix"]}
        vencido = set(cfg["motivos_vencido"])
        carteiras = self._carteiras(regras)
        ids = sorted(v for v, e in carteiras.items() if e in estados)
        de, ate = _inicio(i), _fim(i)
        j_de, j_ate = janela(i)
        corte = self.hoje() - dt.timedelta(days=cfg["dias_inadimplencia"])
        inicio = dt.date.fromisoformat(cache.info.get("inicio") or "2024-01-01")  # das vendas do cache

        # A inadimplência só é calculada para os estados de quem tem o adicional.
        estados_inad = {s["estado"] for s in lista if s["inadimplencia"]}
        ids_inad = [v for v in ids if carteiras[v] in estados_inad]
        inadimplente = {} if cache.sem_credito else dict(self._por_vendedor(
            "SELECT c.id_vendedor, SUM(t.total) FROM titulos_receber t JOIN clientes c ON c.id = t.id_cliente "
            "WHERE t.quitado = 0 AND t.vencimento <= ? AND t.emissao BETWEEN ? AND ? AND c.id_vendedor IN ({ids}) "
            "GROUP BY 1", ids_inad, [corte, _inicio(j_de), _fim(j_ate)]))
        liquido_6m = {vid: m["vendas"] - m["dev"] for vid, m in self._movimento(
            regras, ids_inad, _inicio(j_de), _fim(j_ate), set(), set(), com_brindes=False).items()}
        dados = {
            "mov": self._movimento(regras, ids, de, ate, fora_mix, vencido),
            "positivados": dict(self._por_vendedor(
                "SELECT c.id_vendedor, COUNT(DISTINCT x.id_cliente) FROM vendas_clientes x JOIN clientes c "
                "ON c.id = x.id_cliente WHERE x.tipocliente = 'CLIENTE' AND x.data BETWEEN ? AND ? "
                "AND c.id_vendedor IN ({ids}) GROUP BY 1", ids, [de, ate])),
            "novos": self._novos(ids, de, ate),
            "reativados": self._reativacoes(ids, de, ate, cfg["dias_sem_compra"]),
            "inadimplente": inadimplente, "liquido_6m": liquido_6m, "sem_credito": bool(cache.sem_credito),
            "inicio": inicio,
        }
        nomes = self.nomes()
        numeros = {e: self._numeros_estado([v for v in ids if carteiras[v] == e], dados, nomes) for e in estados}
        metas = self.metas_supervisores(regras, i, cfg_total)
        cartoes = [self._cartao(s, numeros[s["estado"]], metas[s["id"]], cfg) for s in lista]

        avisos = []
        for c in cartoes:
            if c["indicadores"][0]["sem_meta"]:
                avisos.append(f"{c['nome']}: sem meta de faturamento em {curto_mes(i)}; sem ela, a trava zera o prêmio.")
            outros = [x["titulo"].lower() for x in c["indicadores"][1:] if x["sem_meta"]]
            if outros:
                quais = outros[0] if len(outros) == 1 else f"{', '.join(outros[:-1])} e {outros[-1]}"
                avisos.append(f"{c['nome']}: sem meta de {quais} em {curto_mes(i)}; a parcela fica em R$ 0 (as metas "
                              "ficam em Premiações › Configurar).")
        if cache.sem_brindes:
            avisos.append("Os brindes ainda não chegaram do computador da empresa: o vencido conta só as devoluções até a "
                          "próxima atualização.")
        if estados_inad and cache.sem_credito:
            avisos.append("Os títulos a receber ainda não chegaram do computador da empresa: o prêmio da inadimplência "
                          "não é pago até a próxima atualização.")
        if cache.sem_credito and any(s["pesos"]["reativacao"] > 0 for s in lista):
            avisos.append("Os títulos a receber ainda não chegaram do computador da empresa: na reativação, quem não "
                          f"compra desde antes de {inicio.strftime('%m/%Y')} não aparece até a próxima atualização.")
        if estados_inad and _inicio(j_de) < inicio:
            avisos.append(f"A janela da inadimplência começa em {curto_mes(j_de)}, antes do início dos dados "
                          f"({inicio.strftime('%m/%Y')}): o faturamento dos 6 meses fica menor que o real.")
        return {
            **self._base("supervisores", i, meses,
                         abas if abas is not None else self.abas_do_acesso(permitidos, equipes, cfg=cfg_total)),
            "supervisores": cartoes,
            "escalas": {k: cfg[k] for k in ("escala_faturamento", *ESCALAS_CLIENTES, "trava", "bonus", "devolucao")},
            "janela": {"de": texto_mes(j_de), "ate": texto_mes(j_ate), "rotulo": f"{curto_mes(j_de)} a {curto_mes(j_ate)}"},
            "corte_vencimento": corte.isoformat(),
            "dias_atraso": cfg["dias_inadimplencia"],
            "dias_sem_compra": cfg["dias_sem_compra"],
            "inicio_dados": inicio.isoformat(),
            "produtos_fora_mix": self._nomes_produtos(cfg["produtos_fora_mix"]),
            "motivos_vencido": self._nomes_motivos(cfg["motivos_vencido"]),
            "motivos_meta": self._nomes_motivos(sorted(regras.motivos)),
            "canceladas_descontam": not regras.ignorar_canceladas,
            "sem_brindes": bool(cache.sem_brindes),
            "sem_credito": bool(cache.sem_credito),
            "avisos": self.calc.avisos() + avisos,
        }

    # --- comissão ----------------------------------------------------------------------------
    @staticmethod
    def _rota_sql(rota) -> tuple[str, str, list]:
        """Para as consultas das tabelas por cliente (com o apelido i): o LEFT JOIN do cadastro do cliente, a condição das
        rotas (uma ou uma lista: o cliente de qualquer uma delas) e os parâmetros dela. Sem rota, nada a juntar. "sem" =
        cliente sem área no cadastro (ou sem cadastro)."""
        if rota is None:
            return "", "TRUE", []
        rotas = list(rota) if isinstance(rota, (list, tuple, set)) else [rota]
        areas = [r for r in rotas if r != SEM_ROTA]
        partes = ([f"d.id_area IN ({','.join('?' * len(areas))})"] if areas else []) \
            + (["d.id_area IS NULL"] if SEM_ROTA in rotas else [])
        return " LEFT JOIN clientes_detalhes d ON d.id = i.id_cliente", f"({' OR '.join(partes)})", areas

    def _vendas_rota(self, de: dt.date, ate: dt.date, rota, ids: list[int] | None = None) -> list[tuple]:
        """[(vendedor, produto, vendido, comissão, quantidade)] das vendas não canceladas a cliente da rota no mês (ids:
        só esses vendedores). A comissão gravada vem por dia, vendedor e produto (comissoes_vendas não tem o cliente): ela é
        repartida pelos clientes desse dia na proporção do valor de cada um, o que dá a comissão exata do cliente sempre
        que o % do vendedor para o produto não mudou no meio do dia (os itens do mesmo dia têm o mesmo %)."""
        if ids is not None and not ids:
            return []
        junta, cond, params = self._rota_sql(rota)
        so = f" AND id_vendedor IN ({','.join('?' * len(ids))})" if ids is not None else ""
        extra = list(ids) if ids is not None else []
        return self.calc.cache.consulta(
            "WITH k AS (SELECT data, id_vendedor, id_produto, id_cliente, SUM(valor) AS v, SUM(quantidade) AS q "
            f"FROM vendas_clientes_itens WHERE tipocliente = 'CLIENTE' AND data BETWEEN ? AND ?{so} GROUP BY ALL), "
            "t AS (SELECT data, id_vendedor, id_produto, SUM(v) AS v FROM k GROUP BY ALL), "
            "g AS (SELECT data, id_vendedor, id_produto, SUM(comissao) AS c FROM comissoes_vendas "
            f"WHERE tipocliente = 'CLIENTE' AND data BETWEEN ? AND ?{so} GROUP BY ALL) "
            "SELECT i.id_vendedor, i.id_produto, SUM(i.v), "
            "SUM(CASE WHEN t.v <> 0 THEN COALESCE(g.c, 0) * i.v / t.v ELSE 0 END), SUM(i.q) "
            "FROM k i JOIN t USING (data, id_vendedor, id_produto) LEFT JOIN g USING (data, id_vendedor, id_produto)"
            f"{junta} WHERE {cond} GROUP BY 1, 2",
            [de, ate, *extra, de, ate, *extra, *params])

    def _movimento_comissao(self, de: dt.date, ate: dt.date, motivos: list[int],
                            rota=None) -> dict[int, dict[int, dict]]:
        """{vendedor: {produto: vendido, comissão gravada, devolvido, brindes}} do mês, só de tipo CLIENTE. rota: só os
        clientes dessa rota (a comissão das vendas repartida pelos clientes, _vendas_rota)."""
        cache = self.calc.cache
        mov: dict[int, dict[int, dict]] = {}

        def x(vid, pid):
            return mov.setdefault(vid, {}).setdefault(
                pid, {"vendido": 0.0, "comissao": 0.0, "devolvido": 0.0, "brindes": 0.0})

        vendas = (cache.consulta(
            "SELECT id_vendedor, id_produto, SUM(valor), SUM(comissao) FROM comissoes_vendas "
            "WHERE tipocliente = 'CLIENTE' AND data BETWEEN ? AND ? GROUP BY 1, 2", [de, ate]) if rota is None
            else [(vid, pid, valor, com) for vid, pid, valor, com, _ in self._vendas_rota(de, ate, rota)])
        for vid, pid, valor, com in vendas:
            x(vid, pid)["vendido"] += valor
            x(vid, pid)["comissao"] += com
        junta, cond, params = self._rota_sql(rota)
        for vid, pid, valor in cache.consulta(
                f"SELECT i.id_vendedor, i.id_produto, SUM(i.valor) FROM devolucoes_clientes_itens i{junta} WHERE "
                f"i.tipocliente = 'CLIENTE' AND NOT i.cancelada AND i.data BETWEEN ? AND ? AND {cond} GROUP BY 1, 2",
                [de, ate, *params]):
            x(vid, pid)["devolvido"] += valor
        if motivos and not cache.sem_brindes:
            for vid, pid, valor in cache.consulta(
                    f"SELECT i.id_vendedor, i.id_produto, SUM(i.valor) FROM brindes_clientes_itens i{junta} WHERE "
                    f"i.tipocliente = 'CLIENTE' AND i.data BETWEEN ? AND ? AND i.id_motivo IN "
                    f"({','.join('?' * len(motivos))}) AND {cond} GROUP BY 1, 2", [de, ate, *motivos, *params]):
                x(vid, pid)["brindes"] += valor
        return mov

    def _movimento_promotores(self, de: dt.date, ate: dt.date, motivos: list[int],
                              ligacao: dict[int, int]) -> dict[int, dict[int, dict[int, dict]]]:
        """{vendedor que recebe: {promotor: {produto: vendido, comissão (valor do item × % gravado), devolvido,
        brindes}}} do mês, só de tipo CLIENTE e só dos promotores ligados a um vendedor (ligacao: {promotor: vendedor}).
        Sem as tabelas, vazio."""
        cache = self.calc.cache
        mov: dict[int, dict[int, dict[int, dict]]] = {}
        if cache.sem_comissao_promotores or not ligacao:
            return mov
        promotores = sorted(ligacao)
        brinde = f"tipo = 'brinde' AND id_motivo IN ({','.join('?' * len(motivos))})" if motivos else "FALSE"
        for tipo, pr, pid, valor, com in cache.consulta(
                "SELECT tipo, id_promotor, id_produto, SUM(valor), SUM(comissao) FROM comissoes_promotores "
                "WHERE tipocliente = 'CLIENTE' AND data BETWEEN ? AND ? "
                f"AND id_promotor IN ({','.join('?' * len(promotores))}) "
                f"AND (tipo = 'venda' OR (tipo = 'devolucao' AND NOT cancelada) OR ({brinde})) GROUP BY 1, 2, 3",
                [de, ate, *promotores, *motivos]):
            r = mov.setdefault(ligacao[pr], {}).setdefault(pr, {}).setdefault(
                pid, {"vendido": 0.0, "comissao": 0.0, "devolvido": 0.0, "brindes": 0.0})
            if tipo == "venda":
                r["vendido"] += valor
                r["comissao"] += com
            elif tipo == "devolucao":
                r["devolvido"] += valor
            else:
                r["brindes"] += valor
        return mov

    @staticmethod
    def _conta_produto(r: dict, pct_tabela: float | None) -> dict:
        """A comissão de um produto: a gravada menos o devolvido e os brindes × o % de hoje da tabela (em %; None = o
        produto não tem % na tabela e não desconta)."""
        taxa = (pct_tabela or 0.0) / 100
        return {
            "vendido": r["vendido"], "comissao": r["comissao"], "pct": _div(r["comissao"], r["vendido"]),
            "devolvido": r["devolvido"], "brindes": r["brindes"],
            "pct_tabela": None if pct_tabela is None else pct_tabela / 100,
            "desc_devolucoes": r["devolvido"] * taxa, "desc_brindes": r["brindes"] * taxa,
            "liquido": r["comissao"] - (r["devolvido"] + r["brindes"]) * taxa,
            "sem_pct": pct_tabela is None and bool(r["devolvido"] or r["brindes"]),
        }

    def _nomes_promotores(self, ids) -> dict[int, str]:
        cache = self.calc.cache
        ids = sorted(ids)
        if cache.sem_comissao_promotores or not ids:
            return {}
        return {i: nome_bonito(n) for i, n in cache.consulta(
            f"SELECT id, nome FROM promotores WHERE id IN ({','.join('?' * len(ids))})", ids) if n}

    @staticmethod
    def ve_terceirizados(permitidos: set[int] | None, equipes: set[str] | None) -> bool:
        """O resumo dos terceirizados e PJ soma todos eles: só quem vê todos os vendedores (sem lista de vendedores nem
        de equipes na tela Usuários) o vê, como os quadros dos supervisores."""
        return permitidos is None and equipes is None

    def _terceirizados(self, de: dt.date, ate: dt.date, ids: list[int], rota=None) -> dict:
        """O resumo por produto da comissão dos terceirizados e PJ no mês (a aba RESUMO COMISSÃO da planilha do RH): a
        quantidade, o vendido e a comissão que o ERP gravou nas vendas a cliente deles, a quantidade devolvida (devoluções
        não canceladas de cliente, pela data da nota) e a comissão por unidade = comissão ÷ (quantidade − devolvida). O
        total é a soma da comissão, sem desconto. Só os produtos vendidos no mês. rota: só os clientes dessa rota (a
        comissão repartida pelos clientes, _vendas_rota)."""
        cache = self.calc.cache
        prod: dict[int, dict] = {}
        venderam: set[int] = set()
        avisos = []

        def x(pid):
            return prod.setdefault(pid, {"quantidade": 0.0, "vendido": 0.0, "comissao": 0.0, "devolvida": 0.0})

        if ids:
            lista = ",".join("?" * len(ids))
            if rota is None:
                for vid, pid, q, v in cache.consulta(
                        "SELECT id_vendedor, id_produto, SUM(quantidade), SUM(valor) FROM vendas_clientes_itens WHERE "
                        f"tipocliente = 'CLIENTE' AND data BETWEEN ? AND ? AND id_vendedor IN ({lista}) GROUP BY 1, 2",
                        [de, ate, *ids]):
                    x(pid)["quantidade"] += q or 0
                    x(pid)["vendido"] += v or 0
                    venderam.add(vid)
                for pid, c in cache.consulta(
                        "SELECT id_produto, SUM(comissao) FROM comissoes_vendas WHERE tipocliente = 'CLIENTE' "
                        f"AND data BETWEEN ? AND ? AND id_vendedor IN ({lista}) GROUP BY 1", [de, ate, *ids]):
                    x(pid)["comissao"] += c or 0
            else:
                for vid, pid, v, c, q in self._vendas_rota(de, ate, rota, list(ids)):
                    x(pid)["quantidade"] += q or 0
                    x(pid)["vendido"] += v or 0
                    x(pid)["comissao"] += c or 0
                    venderam.add(vid)
            # A data da nota, como o relatório de devoluções do ERP da planilha; sem as notas, a de entrada.
            if cache.sem_devolucoes_notas:
                tabela, data = "devolucoes_clientes_itens", "data"
                avisos.append("As devoluções nota a nota ainda não chegaram do computador da empresa: nos terceirizados "
                              "e PJ, a quantidade devolvida conta pela data de entrada, e não pela data da nota, até a "
                              "próxima atualização.")
            else:
                tabela, data = "devolucoes_notas", "emissao"
            junta, cond, params = self._rota_sql(rota)
            for pid, q in cache.consulta(
                    f"SELECT i.id_produto, SUM(i.quantidade) FROM {tabela} i{junta} WHERE i.tipocliente = 'CLIENTE' "
                    f"AND NOT i.cancelada AND i.{data} BETWEEN ? AND ? AND i.id_vendedor IN ({lista}) AND {cond} "
                    "GROUP BY 1", [de, ate, *ids, *params]):
                if pid in prod:
                    prod[pid]["devolvida"] += q or 0
        vendidos = sorted(p for p, r in prod.items() if r["quantidade"] or r["vendido"] or r["comissao"])
        cadastro = {} if not vendidos else {p: (n, u) for p, n, u in cache.consulta(
            f"SELECT id, nome, unidade FROM produtos WHERE id IN ({','.join('?' * len(vendidos))})", vendidos)}
        produtos = []
        for pid in vendidos:
            r = prod[pid]
            quantidade, devolvida = round(r["quantidade"], 3), round(r["devolvida"], 3)
            nome, unidade = cadastro.get(pid, (None, None))
            produtos.append({
                "id": pid, "nome": _limpar(nome) or f"Produto {pid}", "unidade": _limpar(unidade).upper(),
                "quantidade": quantidade, "vendido": centavos(r["vendido"]),
                "preco_medio": _div(r["vendido"], quantidade), "devolvida": devolvida,
                "comissao": centavos(r["comissao"]),
                "por_unidade": r["comissao"] / (quantidade - devolvida) if quantidade - devolvida > _EPS else None,
            })
        produtos.sort(key=lambda p: p["nome"].upper())  # como na planilha do RH
        nomes = self.nomes()
        # O total soma os valores exatos e arredonda uma vez, como a linha de total do relatório do ERP: somar as linhas
        # já arredondadas pode dar um ou dois centavos de diferença.
        return {
            "produtos": produtos,
            "total": {"vendido": centavos(sum(prod[p]["vendido"] for p in vendidos)),
                      "comissao": centavos(sum(prod[p]["comissao"] for p in vendidos)), "produtos": len(produtos)},
            "vendedores": sorted(({"id": v, "nome": nomes.get(v) or f"Vendedor {v}", "vendeu": v in venderam}
                                  for v in ids), key=lambda v: v["nome"].upper()),
            "sem_devolucoes_notas": bool(cache.sem_devolucoes_notas),
            "avisos": avisos,
        }

    def _avisos_terceirizados(self, i: int, regras, terceiros: set[int], fora: dict[int, int],
                              mov: dict[int, dict[int, dict]]) -> list[str]:
        """Para quem vê os terceirizados: o promotor ligado a um terceirizado ou PJ (a comissão de promotor dele fica fora
        da aba) e quem é do supervisor TERCEIROS no ERP, vendeu no mês e não está na lista nem nas equipes BA e ES."""
        cache = self.calc.cache
        nomes = self.nomes()
        avisos = []
        if fora and not cache.sem_comissao_promotores:
            ps = sorted(fora)
            com = cache.consulta(
                "SELECT id_promotor, SUM(comissao) FROM comissoes_promotores WHERE tipo = 'venda' AND tipocliente = "
                f"'CLIENTE' AND data BETWEEN ? AND ? AND id_promotor IN ({','.join('?' * len(ps))}) GROUP BY 1 ORDER BY 1",
                [_inicio(i), _fim(i), *ps])
            nomes_prom = self._nomes_promotores(p for p, c in com if (c or 0) >= 0.005)
            for p, c in com:
                if (c or 0) >= 0.005:
                    valor = f"{centavos(c):,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")
                    avisos.append(f"A comissão como promotor de {nomes_prom.get(p) or f'Promotor {p}'} em "
                                  f"{rotulo_mes(i)} (R$ {valor}) fica fora da aba: o promotor está ligado a "
                                  f"{nomes.get(fora[p]) or f'Vendedor {fora[p]}'}, que está em Terceirizados e PJ, e esse "
                                  "total soma só a comissão das vendas.")
        do_erp = {v for v, s in cache.consulta("SELECT id, supervisor FROM vendedores")
                  if _limpar(s).upper() == SUPERVISOR_TERCEIROS}
        faltam = sorted((nomes.get(v) or f"Vendedor {v}" for v, por_produto in mov.items()
                         if v in do_erp and v not in terceiros and regras.grupo_conhecido(v) not in ESTADOS
                         and any(r["vendido"] or r["comissao"] for r in por_produto.values())), key=str.upper)
        if faltam:
            um = len(faltam) == 1
            avisos.append(f"{_em_lista(faltam)} {'é' if um else 'são'} do supervisor TERCEIROS no ERP e "
                          f"{'vendeu' if um else 'venderam'} em {rotulo_mes(i)}, mas não {'está' if um else 'estão'} em "
                          "Terceirizados e PJ nem nas equipes BA e ES: a comissão fica fora da aba. Para entrar no total "
                          "dos terceirizados, marque em Premiações › Configurar › Comissão.")
        return avisos

    def _linhas_comissao(self, estados: dict[int, str], mov: dict, mov_prom: dict, pcts: dict,
                         pcts_prom: dict) -> list[dict]:
        """As linhas da tabela dos vendedores (estados: {vendedor: estado}), em ordem de nome; quem não tem venda,
        devolução, brinde nem comissão como promotor fica fora. Cada linha leva em "_sem_pct" quantos produtos (dele ou
        dos promotores ligados a ele) ficaram sem desconto por falta de % na tabela, para o aviso; comissao() tira a
        chave antes de devolver."""
        nomes_produtos = {p["id"]: p["nome"] for p in self._nomes_produtos(
            sorted({pid for vid in estados for pid in mov.get(vid, {})}))}
        nomes_prom = self._nomes_promotores({pr for vid in estados for pr in mov_prom.get(vid, {})})
        nomes = self.nomes()
        linhas = []
        for vid, estado in estados.items():
            n_sem_pct = 0
            produtos = [{"id": pid, "nome": nomes_produtos.get(pid) or f"Produto {pid}",
                         **self._conta_produto(r, pcts.get((vid, pid)))} for pid, r in mov.get(vid, {}).items()]
            soma = lambda k: sum(p[k] for p in produtos)  # noqa: E731
            # Como promotor: um resumo por promotor ligado a ele (o % de cada produto é o do promotor).
            promotores, bruto = [], Counter()
            for pr, por_produto in mov_prom.get(vid, {}).items():
                contas = [self._conta_produto(r, pcts_prom.get((pr, pid))) for pid, r in por_produto.items()]
                s = {k: sum(c[k] for c in contas) for k in ("vendido", "comissao", "devolvido", "desc_devolucoes",
                                                             "brindes", "desc_brindes")}
                s["sem_pct"] = sum(c["devolvido"] + c["brindes"] for c in contas if c["sem_pct"])
                if not (s["vendido"] or s["comissao"] or s["devolvido"] or s["brindes"]):
                    continue
                bruto.update(s)
                n_sem_pct += sum(1 for c in contas if c["sem_pct"])
                promotores.append({
                    "id": pr, "nome": nomes_prom.get(pr) or "Promotor sem nome no ERP",
                    **{k: centavos(x) for k, x in s.items()}, "pct": _div(s["comissao"], s["vendido"]),
                    "liquido": centavos(s["comissao"] - s["desc_devolucoes"] - s["desc_brindes"]),
                })
            vendido, com_bruta = soma("vendido"), soma("comissao")
            if not (vendido or soma("devolvido") or soma("brindes") or promotores):
                continue
            produtos.sort(key=lambda p: (-p["comissao"], -p["devolvido"] - p["brindes"], p["nome"]))
            promotores.sort(key=lambda p: (-p["comissao"], p["nome"]))
            n_sem_pct += sum(1 for p in produtos if p["sem_pct"])
            c, cp = centavos(com_bruta), centavos(bruto["comissao"])
            d = centavos(soma("desc_devolucoes") + bruto["desc_devolucoes"])
            b = centavos(soma("desc_brindes") + bruto["desc_brindes"])
            linhas.append({
                "id": vid, "nome": nomes.get(vid) or f"Vendedor {vid}", "estado": estado,
                "vendido": centavos(vendido), "comissao_vendas": c, "pct": _div(com_bruta, vendido),
                "comissao_promotor": cp,
                "devolvido": centavos(soma("devolvido") + bruto["devolvido"]), "desc_devolucoes": d,
                "brindes": centavos(soma("brindes") + bruto["brindes"]), "desc_brindes": b,
                "a_pagar": centavos(c + cp - d - b),
                "sem_pct": centavos(sum(p["devolvido"] + p["brindes"] for p in produtos if p["sem_pct"])
                                    + bruto["sem_pct"]),
                "produtos": produtos,
                "promotores": promotores,
                "_sem_pct": n_sem_pct,
            })
        linhas.sort(key=lambda v: v["nome"].upper())
        return linhas

    def _filtros_comissao(self, de: dt.date, ate: dt.date, todas: list[dict], do_acesso: dict[int, str],
                          terc_ver: list[int], motivos: list[int], vendedores_escolhidos: list[int] | None,
                          rotas_escolhidas: list | None, vendedor_valido) -> dict:
        """As opções dos filtros da aba Comissão no mês, sem os filtros: os vendedores com linha na tabela (todas) e os
        terceirizados e PJ que venderam a cliente (terc_ver: os que o usuário vê); as rotas (a área do cliente no cadastro
        de hoje) com venda, devolução ou brinde dos motivos desses vendedores (dos terceirizados, só venda), cada uma com
        quem tem movimento nela, para a página recortar uma lista pela outra. Os vendedores e as rotas escolhidos sem
        movimento no mês entram também, para a página mostrar o que foi escolhido; vendedor fora do acesso
        (vendedor_valido) ou rota que não existe -> ValueError. rotulo: o que foi escolhido, para os títulos (com três ou
        mais vendedores ou duas ou mais rotas, que têm nomes longos, quantos); escolhidos: os nomes de todos, para o PDF, o
        Excel e a imagem da tabela."""
        cache = self.calc.cache
        nomes = self.nomes()
        por_rota: dict = {}

        def juntar(sql: str, ids: list[int], extra: list = ()) -> None:
            if not ids:
                return
            for v, a in cache.consulta(
                    f"SELECT DISTINCT i.id_vendedor, d.id_area FROM {sql} i LEFT JOIN clientes_detalhes d "
                    "ON d.id = i.id_cliente WHERE i.tipocliente = 'CLIENTE' AND i.data BETWEEN ? AND ? AND "
                    f"i.id_vendedor IN ({','.join('?' * len(ids))}){extra[0] if extra else ''}",
                    [de, ate, *ids, *(extra[1] if extra else [])]):
                por_rota.setdefault(SEM_ROTA if a is None else a, set()).add(v)

        normais = sorted(do_acesso)
        juntar("vendas_clientes_itens", sorted(set(normais) | set(terc_ver)))
        juntar("devolucoes_clientes_itens", normais, (" AND NOT i.cancelada", []))
        if motivos and not cache.sem_brindes:
            juntar("brindes_clientes_itens", normais,
                   (f" AND i.id_motivo IN ({','.join('?' * len(motivos))})", list(motivos)))

        terc = set(terc_ver)
        venderam = {v for vs in por_rota.values() for v in vs if v in terc}
        vendedores = [{"id": x["id"], "nome": x["nome"], "estado": x["estado"], "terceirizado": False} for x in todas]
        vendedores += sorted(({"id": v, "nome": nomes.get(v) or f"Vendedor {v}", "estado": None, "terceirizado": True}
                              for v in terc_ver if v in venderam), key=lambda x: x["nome"].upper())
        for vendedor in vendedores_escolhidos or ():
            if all(x["id"] != vendedor for x in vendedores):
                estado = vendedor_valido(vendedor)
                if not estado:
                    raise ValueError("um vendedor escolhido não está na aba Comissão do seu acesso")
                vendedores.append({"id": vendedor, "nome": nomes.get(vendedor) or f"Vendedor {vendedor}",
                                   "estado": None if vendedor in terc else estado, "terceirizado": vendedor in terc})
        nomes_area = {a: _limpar(n) for a, n in cache.consulta(
            "SELECT id_area, MAX(area) FROM clientes_detalhes WHERE id_area IS NOT NULL GROUP BY 1")}
        for rota in rotas_escolhidas or ():
            if rota not in por_rota:
                if rota != SEM_ROTA and rota not in nomes_area:
                    raise ValueError("uma rota escolhida não existe no cadastro dos clientes")
                por_rota[rota] = set()
        rotas = sorted(({"id": a, "nome": NOME_SEM_ROTA if a == SEM_ROTA else nomes_area.get(a) or "Rota sem nome",
                         "vendedores": sorted(vs)} for a, vs in por_rota.items()),
                       key=lambda r: (r["id"] == SEM_ROTA, r["nome"].upper()))
        # Os nomes escolhidos, na ordem das listas; no título, a rota com "Rota" na frente (menos a "Sem rota no cadastro").
        nomes_v = [x["nome"] for x in vendedores if x["id"] in (vendedores_escolhidos or ())]
        rotas_r = [r for r in rotas if r["id"] in (rotas_escolhidas or ())]
        nomes_r = [r["nome"] for r in rotas_r]
        titulo_r = [r["nome"] if r["id"] == SEM_ROTA else f"Rota {r['nome']}" for r in rotas_r]
        partes = ([_resumo_nomes(nomes_v, "vendedores")] if nomes_v else []) \
            + ([_resumo_nomes(titulo_r, "rotas", ate=1)] if titulo_r else [])
        return {"vendedor": vendedores_escolhidos, "rota": rotas_escolhidas,
                "terceirizado": bool(vendedores_escolhidos) and all(v in terc for v in vendedores_escolhidos),
                "rotulo": " · ".join(partes), "escolhidos": {"vendedores": nomes_v, "rotas": nomes_r},
                "vendedores": vendedores, "rotas": rotas}

    def comissao(self, mes: str | None = None, permitidos: set[int] | None = None,
                 equipes: set[str] | None = None, abas: list[str] | None = None, vendedor=None, rota=None,
                 quadros: list[str] | None = None) -> dict:
        """A comissão de cada vendedor das equipes BA e ES no mês: a das vendas (gravada pelo ERP) mais a de promotor (o
        valor de cada item × o % do promotor gravado nele, nas vendas dos promotores ligados a ele), menos as devoluções
        e os brindes escolhidos × o % de hoje da tabela (do vendedor ou do promotor) para o produto. Os terceirizados e PJ
        (lista em Configurar) saem dessa lista e vão num resumo por produto à parte, só para quem vê todos os vendedores.
        abas: as que o usuário vê (None = abas_do_acesso só pelos vendedores). vendedor/rota: os filtros da página
        (ler_filtros; um ou vários de cada): só as linhas desses vendedores (os terceirizados e PJ escolhidos, no resumo
        deles, que soma só eles) e só os clientes dessas rotas (a área do cadastro de hoje). Com rota, a comissão como
        promotor fica fora (o cache não tem o cliente dessas vendas) e a página avisa quanto. As opções dos dois filtros vêm em "filtros" (_filtros_comissao). quadros: os
        liberados para o usuário na configuração da página (None = todos); "quadros" na resposta = os que ele vê
        (quadros_do_acesso): sem a Comissão dos vendedores, a lista deles vem vazia; sem a Comissão por produto, as linhas
        vêm sem os produtos e os promotores; sem os Terceirizados e PJ, sem o resumo deles."""
        vendedores, rotas = ler_filtros(vendedor, rota)
        escolhidos = None if vendedores is None else set(vendedores)
        vistos = self.quadros_do_acesso(permitidos, equipes, quadros)
        self._conferir(detalhe=True)
        cache = self.calc.cache
        if cache.sem_comissao:
            raise RuntimeError("a comissão das vendas ainda não chegou do computador da empresa; a aba aparece depois "
                               "da próxima atualização")
        i, meses = self._escolher_mes(mes, self.meses_dados(), "com dados")
        de, ate = _inicio(i), _fim(i)
        regras = self.calc.regras()
        cfg = self.config.atual()["comissao"]
        motivos = cfg["motivos_brindes"]
        terceiros = set(cfg["terceirizados"])
        ver_terceiros = "terceirizados" in vistos  # já só para quem vê todos os vendedores (quadros_do_acesso)
        ver_vendedores, ver_produtos = "vendedores" in vistos, "produtos" in vistos
        # O promotor ligado a um terceirizado ou PJ não entra: o total deles soma só a comissão das vendas.
        ligacao = {x["promotor"]: x["vendedor"] for x in cfg["promotores"] if x["vendedor"] not in terceiros}
        fora = {x["promotor"]: x["vendedor"] for x in cfg["promotores"] if x["vendedor"] in terceiros}
        pcts = {(v, p): pct for v, p, pct in cache.consulta(
            "SELECT id_vendedor, id_produto, MAX(pct) FROM comissoes_percentuais GROUP BY 1, 2")}
        pcts_prom = {} if cache.sem_comissao_promotores else {(pr, p): pct for pr, p, pct in cache.consulta(
            "SELECT id_promotor, id_produto, MAX(pct) FROM comissoes_percentuais_promotores GROUP BY 1, 2")}
        mov = self._movimento_comissao(de, ate, motivos)
        mov_prom = self._movimento_promotores(de, ate, motivos, ligacao)

        def do_estado(vid: int) -> str | None:
            """O estado do vendedor, se ele é das equipes BA e ES do acesso (e não está nos terceirizados e PJ) e o
            usuário vê o quadro Comissão dos vendedores."""
            estado = regras.grupo_conhecido(vid)
            if ver_vendedores and estado in ESTADOS and vid not in terceiros \
                    and (equipes is None or estado in equipes) and (permitidos is None or vid in permitidos):
                return estado
            return None

        do_acesso = {vid: e for vid in sorted(set(mov) | set(mov_prom)) if (e := do_estado(vid))}
        todas = self._linhas_comissao(do_acesso, mov, mov_prom, pcts, pcts_prom)
        terc_ver = sorted(terceiros) if ver_terceiros else []
        filtros = self._filtros_comissao(de, ate, todas, do_acesso, terc_ver, motivos, vendedores, rotas,
                                         lambda v: "TERC" if v in terc_ver else do_estado(v))
        estados = {v: e for v, e in do_acesso.items() if escolhidos is None or v in escolhidos}
        if rotas is None:
            linhas = [x for x in todas if escolhidos is None or x["id"] in escolhidos]
        else:  # só os clientes das rotas; sem a comissão como promotor (o cache não tem o cliente dessas vendas)
            linhas = self._linhas_comissao(estados, self._movimento_comissao(de, ate, motivos, rotas), {}, pcts,
                                           pcts_prom)
        n_sem_pct = sum(x.pop("_sem_pct") for x in linhas)
        for x in todas:
            x.pop("_sem_pct", None)
        if not ver_produtos:  # o detalhe de cada linha é o quadro Comissão por produto
            for x in linhas:
                x["produtos"], x["promotores"] = [], []

        chaves =("vendido", "comissao_vendas", "comissao_promotor", "devolvido", "desc_devolucoes", "brindes",
                  "desc_brindes", "a_pagar", "sem_pct")
        total = {k: centavos(sum(v[k] for v in linhas)) for k in chaves}
        total.update(pct=_div(total["comissao_vendas"], total["vendido"]), vendedores=len(linhas))
        por_estado = [{"estado": e, "vendedores": sum(1 for v in linhas if v["estado"] == e),
                       "a_pagar": centavos(sum(v["a_pagar"] for v in linhas if v["estado"] == e))}
                      for e in ESTADOS if any(v["estado"] == e for v in linhas)]
        avisos = []
        if cache.sem_comissao_promotores:
            avisos.append("A comissão de promotor ainda não chegou do computador da empresa: a aba mostra só a comissão "
                          "das vendas até a próxima atualização.")
        if cache.sem_brindes:
            avisos.append("Os brindes ainda não chegaram do computador da empresa: a comissão das vendas está sem o "
                          "desconto deles até a próxima atualização.")
        if n_sem_pct:
            valor = _reais(total["sem_pct"])
            avisos.append(f"R$ {valor} em devoluções e brindes ({n_sem_pct} produto{'s' if n_sem_pct != 1 else ''} "
                          "de algum vendedor) não descontam: o vendedor (ou o promotor) não tem % de comissão para o "
                          "produto na tabela do ERP." + (" Veja em Comissão por produto." if ver_produtos else ""))
        if rotas is not None:
            sem_rota = centavos(sum(x["comissao_promotor"] for x in todas if x["id"] in estados))
            if sem_rota >= 0.005:
                # de quem é: dos vendedores escolhidos (só os com comissão de promotor no mês)
                quem = [x["nome"] for x in todas if x["id"] in estados and x["comissao_promotor"]]
                de_quem = "" if escolhidos is None else " de " + (_em_lista(quem) if len(quem) <= 3
                                                                  else f"{len(quem)} dos vendedores escolhidos")
                avisos.append(f"Com rota no filtro, a comissão como promotor fica fora (R$ {_reais(sem_rota)} em "
                              f"{rotulo_mes(i)}{de_quem}): o painel não recebe o cliente das vendas com promotor, então "
                              "não dá para saber a rota delas. Sem rota no filtro, ela aparece na coluna Como promotor.")
        terceirizados = None
        terc_escolhidos = [v for v in terc_ver if escolhidos is None or v in escolhidos]
        if terc_escolhidos:  # os terceirizados e PJ do filtro (sem filtro de vendedor, todos)
            terceirizados = self._terceirizados(de, ate, terc_escolhidos, rotas)
            avisos += terceirizados.pop("avisos")
        if ver_terceiros and vendedores is None and rotas is None:  # avisos da lista inteira: só sem filtro
            avisos += self._avisos_terceirizados(i, regras, terceiros, fora, mov)
        return {
            **self._base("comissao", i, meses, abas if abas is not None else self.abas_do_acesso(permitidos, equipes)),
            "vendedores": linhas,
            "total": total,
            "por_estado": por_estado,
            "terceirizados": terceirizados,
            "quadros": vistos,
            "filtros": filtros,
            "motivos_brindes": self._nomes_motivos(motivos),
            "sem_brindes": bool(cache.sem_brindes),
            "sem_comissao_promotores": bool(cache.sem_comissao_promotores),
            "avisos": self.calc.avisos() + avisos,
        }

    # --- nomes e Configurar -----------------------------------------------------------------
    def _nomes_produtos(self, ids: list[int]) -> list[dict]:
        if not ids:
            return []
        nomes = dict(self.calc.cache.consulta(
            f"SELECT id, nome FROM produtos WHERE id IN ({','.join('?' * len(ids))})", list(ids)))
        return [{"id": p, "nome": nomes.get(p) or f"Produto {p}"} for p in ids]

    def _nomes_motivos(self, ids: list[int]) -> list[dict]:
        nomes = dict(self.calc.cache.consulta("SELECT id, nome FROM motivos"))
        return [{"id": m, "nome": nomes.get(m) or f"Motivo {m}"} for m in ids]

    def config_dados(self, mes: str | None = None) -> dict:
        """Para Configurar: as regras, o padrão, os motivos de devolução, os produtos vendidos no último ano (para
        escolher os de fora do mix) e as metas automáticas de faturamento e clientes de cada supervisor no mês."""
        self._conferir()
        i, meses = self._escolher_mes(mes)
        regras = self.calc.regras()
        cfg = self.config.atual()
        cache = self.calc.cache
        desde = (cache.data_ref().replace(day=1) - dt.timedelta(days=365)).replace(day=1)
        produtos = [{"id": p, "nome": n, "linha": li or "", "vendido_12m": round(v or 0, 2)}
                    for p, n, li, v in cache.consulta(
                        "SELECT p.id, p.nome, p.linha, SUM(v.valor) FROM vendas_itens v JOIN produtos p "
                        "ON p.id = v.id_produto WHERE v.data >= ? GROUP BY 1, 2, 3 ORDER BY 4 DESC", [desde])]
        citados = {p["id"] for p in produtos}
        produtos += [x for x in self._nomes_produtos(cfg["supervisores"]["produtos_fora_mix"]) if x["id"] not in citados]
        metas = self.metas_supervisores(regras, i, cfg)
        return {
            "config": cfg, "padrao": padrao(), "mes": _mes(i), "meses": [_mes(m) for m in meses],
            "motivos": [{"id": m, "nome": n} for m, n in sorted(cache.consulta("SELECT id, nome FROM motivos"))],
            "produtos": produtos,
            "automatico": {sid: {"fat": m["auto"]["fat"], "cli": m["auto"]["cli"]} for sid, m in metas.items()},
            **self._config_promotores(cfg, regras, desde),
            "terceirizaveis": self._config_terceirizados(cfg, regras, desde),
        }

    def _config_terceirizados(self, cfg: dict, regras, desde: dt.date) -> list[dict]:
        """Para Configurar › Comissão › Terceirizados e PJ: os vendedores que dá para marcar (os marcados, os do padrão,
        os do supervisor TERCEIROS no ERP e os com comissão gravada desde `desde`), com a equipe nas Metas, se são do
        supervisor TERCEIROS, a comissão desde `desde` e se estão inativos. Os marcados primeiro, depois pela comissão."""
        cache = self.calc.cache
        marcados = set(cfg["comissao"]["terceirizados"])
        com_ano = {} if cache.sem_comissao else dict(cache.consulta(
            "SELECT id_vendedor, SUM(comissao) FROM comissoes_vendas WHERE tipocliente = 'CLIENTE' AND data >= ? "
            "GROUP BY 1", [desde]))
        cadastro = {v: (n, _limpar(s).upper() == SUPERVISOR_TERCEIROS, bool(ina))
                    for v, n, s, ina in cache.consulta("SELECT id, nome, supervisor, inativo FROM vendedores")}
        ids = (marcados | set(TERCEIRIZADOS_PADRAO) | {v for v, (_, t, _) in cadastro.items() if t}
               | {v for v, c in com_ano.items() if (c or 0) >= 0.005})
        nomes = self.nomes()
        saida = []
        for v in ids:
            nome, terceiros_erp, inativo = cadastro.get(v, (None, False, False))
            saida.append({"id": v, "nome": nomes.get(v) or nome_vendedor(nome) or f"Vendedor {v}",
                          "equipe": regras.grupo_conhecido(v), "terceiros_erp": terceiros_erp, "inativo": inativo,
                          "comissao_12m": round(com_ano.get(v) or 0, 2)})
        saida.sort(key=lambda x: (x["id"] not in marcados, -x["comissao_12m"], x["nome"].upper()))
        return saida

    def _config_promotores(self, cfg: dict, regras, desde: dt.date) -> dict:
        """Para Configurar › Comissão: os promotores que dá para ligar (os já ligados, os do padrão e os com comissão
        gravada desde `desde`, com ela) e os vendedores que podem receber (os das equipes BA e ES que não estão inativos
        e os já ligados)."""
        cache = self.calc.cache
        ligados = {x["promotor"]: x["vendedor"] for x in cfg["comissao"]["promotores"]}
        sem = bool(cache.sem_comissao_promotores)
        com_ano = {} if sem else dict(cache.consulta(
            "SELECT id_promotor, SUM(comissao) FROM comissoes_promotores WHERE tipo = 'venda' AND tipocliente = 'CLIENTE' "
            "AND data >= ? GROUP BY 1", [desde]))
        cadastro = {} if sem else {i: (n, ina) for i, n, ina in cache.consulta("SELECT id, nome, inativo FROM promotores")}
        ids = set(ligados) | {p for p, _ in PROMOTORES_PADRAO} | {p for p, v in com_ano.items() if (v or 0) >= 0.005}
        promotores = sorted(({
            "id": p, "nome": nome_bonito(cadastro[p][0]) if cadastro.get(p, (None,))[0] else f"Promotor {p}",
            "inativo": bool(cadastro.get(p, (None, 0))[1]), "comissao_12m": round(com_ano.get(p) or 0, 2),
        } for p in ids), key=lambda x: (-x["comissao_12m"], x["nome"]))
        nomes = self.nomes()
        vendedores = []
        for v, nome, inativo in cache.consulta("SELECT id, nome, inativo FROM vendedores"):
            estado = regras.grupo_conhecido(v)
            if (estado in ESTADOS and not inativo) or v in ligados.values():
                vendedores.append({"id": v, "nome": nomes.get(v) or nome_vendedor(nome) or f"Vendedor {v}",
                                   "estado": estado, "inativo": bool(inativo)})
        vendedores.sort(key=lambda x: x["nome"].upper())
        return {"promotores": promotores, "vendedores_comissao": vendedores, "sem_comissao_promotores": sem}
