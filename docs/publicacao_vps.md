# Painel na internet: bi.maisvida.cloud

Este guia explica como os números chegam ao site **https://bi.maisvida.cloud** e o que fazer para mantê-los em
dia. A primeira parte é para quem cuida dos dados no dia a dia e não exige saber nada de servidor. A
[parte técnica](#parte-técnica-para-quem-cuida-do-servidor), no fim, é para quem mexe no servidor.

## Em resumo

- O site **não lê o banco do ERP sozinho**. Ele mostra os números que recebe.
- **Desde 15/12/2026 quem manda os números é o coletor:** um programa na rede do servidor do ERP que lê o banco direto
  (só leitura) e manda ao site às 07:00, 12:00 e 15:00, de segunda a sábado. Ninguém precisa copiar o banco nem deixar
  o painel aberto. Veja [O coletor](#o-coletor-ler-o-erp-sem-a-cópia).
- O jeito de antes ficou de **reserva**: o computador da empresa manda números novos quando **chega uma cópia nova do
  banco** e **o painel está aberto nele**. Esse envio está desligado (`enviar_para =` vazio no `config.ini` desse
  computador); para religar, veja [Voltar para a cópia](#voltar-para-a-cópia-a-reserva).
- Não existe botão para apertar no site.

## Como funciona

> As seções daqui até [O coletor](#o-coletor-ler-o-erp-sem-a-cópia) descrevem o jeito de reserva (a cópia do banco e o
> painel aberto no computador da empresa). Valem se o envio desse computador for religado.

```
  1. Cópia do banco do ERP        2. Painel aberto no PC              3. Site
     (arquivo de ~7 GB)     ──►      lê o banco e resume       ──►     bi.maisvida.cloud
                                     os números (~40 MB)               troca os números
                                     e manda pela internet
```

O banco inteiro não vai para o site: são 7 GB, e o painel só precisa do resumo de vendas, clientes e
devoluções, que tem uns 40 MB compactado (com o detalhe por cliente, os pedidos e as parcelas uma a uma; medido em
14/12/2026). Isso também é mais seguro, porque o banco do ERP nunca sai da empresa.

| Termo | O que é |
|---|---|
| **PC da empresa** | O computador onde a cópia do banco é feita e onde o painel roda (usuário do Windows: Micro). |
| **Painel do PC** | O programa aberto pelo `iniciar.bat`. Enquanto roda, fica uma janela preta aberta. **Fechar essa janela faz o PC parar de mandar dados.** |
| **Site** | https://bi.maisvida.cloud, o endereço que todo mundo acessa. |
| **Servidor** | O computador na internet que hospeda o site. Só a parte técnica mexe nele. |

## Atualizar os dados de vendas (todo dia)

1. **Copie o banco do ERP para o PC**, substituindo o arquivo anterior. O nome e a pasta precisam ser
   exatamente estes, senão o painel não encontra a cópia:

   `C:\Users\Micro\Documents\banco de dados\LATICINIOMAISVIDALTDA.GDB`

2. **Confira se o painel do PC está aberto**, ou seja, se existe a janela preta do painel. Se não existir, dê
   dois cliques em:

   `C:\Users\Micro\Desktop\BI MAIS VIDA\bi-mais-vida\iniciar.bat`

   Ele também abre o painel no navegador, que você pode fechar. A janela preta precisa ficar aberta, mas pode
   ser minimizada.

3. **Espere uns 4 minutos.** O painel percebe a cópia nova sozinho, lê o banco (uns 2 minutos) e manda os
   números para o site.

4. **Confira no site**, como explicado em [Conferir se o site está em dia](#conferir-se-o-site-está-em-dia).

Se o painel tentar ler o banco antes de a cópia terminar, aparece um erro e ele tenta de novo sozinho no
minuto seguinte. Não é preciso fazer nada.

## Atualizar as metas (início do mês)

As metas vêm de duas planilhas que ficam no PC:

| Planilha | O que tem |
|---|---|
| `C:\Users\Micro\Documents\METAS.xlsx` | Metas de faturamento, mussarela, outras linhas e clientes, por vendedor e mês |
| `C:\Users\Micro\Documents\METAS PRODUTOS.xlsx` | Metas de volume por produto e vendedor (BA) |

1. Abra a planilha, acrescente as linhas do mês novo e **salve com o mesmo nome, na mesma pasta**.
2. **Feche o Excel.**
3. Com o painel do PC aberto, a planilha vai para o site em até 1 minuto.

Para o site aceitar a planilha:

- **Não renomeie nem apague colunas.** As colunas podem estar em qualquer ordem e pode haver colunas a mais,
  mas estas precisam existir com estes nomes:
  - `METAS.xlsx`: ID_VENDEDOR, VENDEDOR, META FATURAMENTO, META MUSSARELA, META OUTRAS LINHAS, META CLIENTE e
    DATA.
  - `METAS PRODUTOS.xlsx`: DATA, ID_VENDEDOR, VENDEDOR, ID_PRODUTO, PRODUTO e META VOLUME.
- Na coluna DATA, qualquer dia do mês da meta serve: o painel só olha o mês.
- Salve como `.xlsx`, e não como `.xls` ou `.csv`.

Se a planilha tiver problema, o site a recusa e continua com a versão anterior. O motivo aparece no rodapé do
painel do PC (veja [O site não atualizou](#o-site-não-atualizou)).

## Conferir se o site está em dia

No site, olhe dois lugares:

| Onde | Exemplo | O que quer dizer |
|---|---|---|
| Embaixo do título "Acompanhamento de Metas" | `dados até quarta, 14/10` | Último dia com vendas nos números. A cópia feita de manhã costuma trazer as vendas até o dia anterior. |
| Rodapé (fim da página) | `Fonte: cópia do ERP de 15/10/2026 às 08:10` | Quando a cópia do banco usada foi feita. Deve ser a de hoje. |
| Rodapé | `Recebidos no servidor em 15/10/2026 às 08:12` | Quando o site recebeu esses números. |

No **painel do PC**, quem é administrador vê no rodapé `Enviado ao servidor em ...` quando o envio deu certo,
ou `Envio ao servidor falhou: ...` com o motivo.

## O site não atualizou

Siga na ordem e pare quando resolver:

1. **O painel do PC está aberto?** Se a janela preta foi fechada, nada é enviado. Abra o `iniciar.bat` e espere
   uns 4 minutos.
2. **A cópia foi para o lugar certo?** Confira o nome e a pasta do passo 1 de
   [Atualizar os dados de vendas](#atualizar-os-dados-de-vendas-todo-dia). Uma cópia com outro nome, como
   "LATICINIOMAISVIDALTDA (2).GDB", não é lida.
3. **O rodapé do painel do PC mostra "Envio ao servidor falhou"?** Veja a tabela abaixo.
4. **Ainda não?** No painel do PC, clique em **Atualizar dados**, no topo da página (só aparece para
   administradores). Ele lê o banco de novo e manda em seguida.
5. **Ainda não?** Feche a janela preta e abra o `iniciar.bat` de novo. Ao abrir, o painel tenta enviar na hora.
   Depois de uma falha, ele espera entre uma tentativa e outra (2, 4, 8 e 16 minutos, e depois a cada 30).

| Mensagem no rodapé do painel do PC | O que fazer |
|---|---|
| `sem conexão com https://bi.maisvida.cloud` | A internet do PC caiu ou o site está fora do ar. Tente abrir o site no PC. Se ele também não abrir, chame quem cuida do servidor. |
| `o relógio do computador que envia está mais de 15 min diferente do VPS` | Acerte a hora do Windows: Configurações › Hora e idioma › Data e hora › **Sincronizar agora**. |
| `METAS.xlsx recebida não pôde ser lida` (ou `METAS PRODUTOS.xlsx`) | A planilha foi salva com problema. Veja os cuidados em [Atualizar as metas](#atualizar-as-metas-início-do-mês), corrija e salve de novo. |
| `assinatura inválida` | A chave do PC e a do servidor ficaram diferentes. Chame quem cuida do servidor (veja [Trocar a chave de envio](#trocar-a-chave-de-envio)). |
| `Falha ao ler o banco` ou `falta a senha do banco` | O problema é no PC, e não no site. Veja "Se algo der errado" no [README](../README.md). O mais comum é o serviço *Firebird Server - DefaultInstance* parado. |

A mesma mensagem aparece na janela preta do painel e fica gravada em
`C:\Users\Micro\Desktop\BI MAIS VIDA\bi-mais-vida\logs\bi.log`.

## Se o PC ficar desligado

O site continua no ar com os últimos números recebidos, e o rodapé mostra de quando eles são. Quando o PC voltar
e o painel for aberto, ele manda o que tiver de mais novo.

## Fazer o painel abrir junto com o Windows

Assim ninguém precisa lembrar de abrir o painel:

1. Aperte **Win + R**, digite `shell:startup` e aperte Enter. Abre uma pasta.
2. Nessa pasta, clique com o botão direito › **Novo › Atalho**.
3. Em "Procurar", escolha `C:\Users\Micro\Desktop\BI MAIS VIDA\bi-mais-vida\iniciar.bat` e conclua.

Da próxima vez que o Windows ligar, o painel abre sozinho.

## O coletor: ler o ERP sem a cópia

> **Situação: ligado desde 15/12/2026, às 17h45.** O coletor está no servidor Linux, em `/opt/bi-coletor`, e lê o ERP
> às 07:00, 12:00 e 15:00, de segunda a sábado (até 17/12/2026, às 06:30, 12:30 e 19:00). A primeira leitura com envio foi às 17h46 do mesmo dia (5 min 29 s de
> leitura, 37,5 MB enviados, aceitos pelo site às 17h51). O envio do computador da empresa foi desligado em seguida.

O coletor é um programa pequeno que fica numa máquina da rede do servidor do ERP (o servidor Linux, em Docker, ao lado
do cliente do Força de Vendas e separado dele). Nos horários marcados ele conecta no banco do ERP, lê o que o painel
usa e manda ao site. É o mesmo pacote que o PC mandava: o site não mudou.

```
  Servidor do ERP                 Coletor (na mesma rede)              Site
  banco em uso        ◄── lê ──   contêiner bi_coletor        ──►      bi.maisvida.cloud
  (nada é copiado)                resume e manda (~40 MB)              troca os números
```

O que muda no dia a dia:

| Antes, com a cópia | Desde 15/12/2026, com o coletor |
|---|---|
| Alguém traz a cópia do banco (7 GB) todo dia | Ninguém copia nada |
| O painel do PC precisa ficar aberto | O PC pode ficar desligado |
| O site mostra as vendas até a cópia da manhã | O site mostra as vendas até a última leitura do dia, inclusive as de hoje, ainda parciais |
| As planilhas de metas vão junto | O coletor não manda planilhas: o site fica com as que tem, e as metas novas vêm da **Aprovação de metas**, no próprio site |

**A leitura só lê** (a única gravação, desligada até alguém ligar, está em
[Gravação do limite e do prazo no ERP](#gravação-do-limite-e-do-prazo-no-erp)). O que garante isso:

1. **A conexão é aberta em modo somente leitura.** O próprio banco recusa qualquer gravação nela, seja qual for o
   usuário. Conferido em 15/12/2026 numa cópia do banco: como `SYSDBA`, e pulando o item 2 de propósito, incluir,
   alterar, apagar, criar tabela e apagar tabela foram todos recusados pelo Firebird
   (`attempted update during read-only transaction`).
2. **O programa só manda consultas (`SELECT`).** As 36 consultas da extração estão escritas no código, nada vem de
   fora, e os testes automáticos conferem uma a uma. Qualquer outro comando é recusado antes de chegar ao banco.
3. **Usuário só de leitura (o mais seguro; hoje não está em uso).** Com um usuário que só tem permissão de ler as
   25 tabelas do painel, o banco recusa a gravação também pela permissão. Em 15/12/2026 o TI e o responsável pelo BI
   decidiram usar o `SYSDBA`, o administrador do banco: com ele valem os itens 1 e 2. Para trocar depois, veja
   [Usuário de leitura no Firebird](#usuário-de-leitura-no-firebird).

Ele também não abre o arquivo do banco pela pasta compartilhada (conecta no Firebird do servidor), não abre porta
nenhuma na rede (só faz conexões de saída) e não fica conectado: conecta, lê por uns 2 a 3 minutos e desconecta.

### Gravação do limite e do prazo no ERP

Desde dez/2026 o coletor pode fazer **duas** gravações no ERP, quando alguém com a permissão pede no site: o limite de
crédito e o prazo do cadastro de um cliente (página Reavaliação de Crédito, botão "Gravar no ERP"; veja o README,
"Gravar no ERP") e o setor do cadastro de um funcionário da Laticínio (página Custo Pessoal, "Trocar o setor de
alguém"; veja "Troca de setor no ERP", abaixo). Vem **desligada**: o coletor só passa a gravar quando alguém escreve `ligada = sim` em `[gravacao]`
no `config.ini` dele. O site não consegue ligar.

O que o coletor faz com um pedido:

1. Confere a assinatura da ordem (a chave de envio, a mesma do site) e o formato de cada campo. A ordem traz só o
   cliente, o limite e o prazo de antes e os novos: nunca um comando.
2. Abre uma conexão à parte, só para isso, e relê o cadastro do cliente.
3. Só grava se o cadastro ainda está com o limite e o prazo que a pessoa viu ao pedir e se o prazo novo existe e está
   ativo. Muda uma linha de `CLIENTES`, três colunas: `LIMITECREDITO`, `ID_OPCAOPAGAMENTO` e `DATAULTIMAATUALIZACAO`.
4. Relê, confere e confirma. Se o cadastro do cliente está em uso no ERP naquele instante, não espera: desiste sem
   gravar e tenta de novo 20 segundos depois.

Cada gravação leva uns 20 milésimos de segundo e fica registrada em `logs/gravacoes.log`, na pasta do coletor. Ensaiado
em 21/12/2026 numa cópia do banco, com o Firebird 2.1 (`logs/ensaio_gravacao_modulo.py`).

**Para ligar** (depois de publicar o código no site e de atualizar o coletor, em qualquer ordem):

1. No servidor do coletor, em `/opt/bi-coletor/config.ini`, acrescente (o arquivo é montado sozinho no contêiner: grave
   por cima com `cat >`, e não com um editor que troca o arquivo):
   ```ini
   [gravacao]
   ligada = sim
   ```
   Vale em 20 segundos, sem reiniciar. `docker compose run --rm coletor python coletor.py --testar` mostra "LIGADA".
2. No site, em Reavaliação de Crédito › **Configurar**, marque em "Quem pode gravar no ERP" as pessoas que vão usar o
   botão. Ninguém vem marcado.
3. Na primeira vez, grave um cliente combinado com alguém olhando o cadastro dele no ERP.

**Para desligar na hora:** `ligada = nao` no mesmo lugar (ou `docker stop bi_coletor`, que para tudo). Os pedidos que
estiverem esperando expiram em 3 minutos, sem gravar.

O usuário do Firebird precisa poder alterar essas três colunas de `CLIENTES` (e `ID_SETOR` de `FUNCIONARIOS`, para a
troca de setor). O `SYSDBA`, em uso desde 15/12/2026, pode. Com um usuário só de leitura, a gravação é recusada pelo
banco e a página mostra o erro.

### Troca de setor no ERP

Na página Custo Pessoal, em "Trocar o setor de alguém", o setor de quem é da Laticínio (matriz e filiais, CNPJ
96.845.748) vai também para o cadastro do funcionário no ERP. Usa a mesma chave `[gravacao] ligada` do coletor e o
mesmo caminho da gravação do crédito (ordem assinada na resposta do sinal, instrução fixa, registro no site, expira em
3 minutos). O coletor precisa estar com o código que conhece a ordem de setor: o de antes não recebe essas ordens, e a
página diz que falta atualizá-lo.

1. O coletor relê o funcionário pelo número dele e só grava se o CPF confere com o da pessoa do extrato, se o cadastro
   está ativo, se o setor ainda é o que a pessoa viu e se o setor novo existe em `SETORES` (e não é um dos
   "NAO USAR"). Muda uma linha de `FUNCIONARIOS`, uma coluna: `ID_SETOR` (o gatilho do ERP carimba
   `ULTIMAATUALIZACAO`).
2. O BI muda o setor da pessoa quando o coletor confirma; a página mostra "gravando" até lá.
3. Fica só no BI, sem ir ao ERP: a aba da planilha, o setor de quem é de outra empresa (Transportadora, Fazenda) e o de
   quem é da Laticínio sem um cadastro ativo único com o CPF dele no ERP.

**Quem pode:** no site, na própria página Custo Pessoal, o administrador marca em "Quem pode gravar o setor no Magis"
as pessoas (entre as que têm a página). Ninguém vem marcado. Na primeira vez, troque o setor de alguém combinado com
quem olha o cadastro no ERP.

Ensaiado em 24/12/2026 (`logs/ensaio_gravacao_setor.py`). **Atenção:** a trava entre duas conexões (o ERP editando o
mesmo funcionário) não pode ser ensaiada numa cópia do arquivo `.GDB` tirada com o banco em uso: nela o Firebird não
percebe o conflito e para com "wrong record version", e o mesmo acontece com a gravação do crédito: é da cópia, não do
código. Num banco novo, no mesmo Firebird 2.1, a gravação desistiu na hora, como deve. Nunca grave numa cópia assim.

### Conferir se o coletor está funcionando

No site, na página **Sincronização** (quem a tem marcada em Usuários): ela diz se o site está *Em dia*, quando o ERP
foi lido, quando os dados chegaram, se o coletor está ligado (ele dá um sinal ao site a cada 20 segundos) e qual é a
próxima leitura, e lista as últimas sincronizações. O rodapé de todas as páginas também mostra `Fonte: ERP lido em ...`,
com a **hora da leitura** do coletor, que deve ser a do último horário marcado. Os horários ficam no `config.ini` do
coletor (`horarios = 07:00, 12:00, 15:00`, por exemplo).

Para não esperar o próximo horário, o administrador clica em **Sincronizar agora** nessa página: o coletor pega o
pedido em até 20 segundos, lê o ERP e manda os dados (6 a 8 minutos no total, com uma barra de andamento). O botão fica
desligado, com o motivo escrito, se o coletor está sem sinal, se já há uma leitura em andamento ou se a última terminou
há menos de 15 minutos.

### O site não atualizou (com o coletor)

Quem tem acesso à máquina do coletor confere, nela:

```bash
docker ps --filter name=bi_coletor     # está no ar?
docker logs --tail 50 bi_coletor       # o que ele fez por último
```

| O que aparece | O que quer dizer e o que fazer |
|---|---|
| Na página Sincronização: **Coletor sem sinal** | O coletor está parado ou a máquina dele ficou sem internet. Confira com o `docker ps` (linha de baixo). Os dados do site continuam os da última leitura. |
| Na página Sincronização: **Falhou, vai tentar de novo** | A página mostra o motivo que o coletor informou e a hora da nova tentativa; as linhas abaixo dizem o que fazer em cada caso. |
| `o site não respondeu ao sinal` | O site estava fora do ar, sem a versão da página Sincronização ou a internet caiu. É só informação: a leitura do ERP e o envio dos dados seguem iguais, e o aviso `o site voltou a responder ao sinal` aparece quando normaliza. |
| O `docker ps` não mostra o `bi_coletor` | Alguém parou o coletor (o TI para as conexões com o banco para atualizar o ERP) e não religou. `docker start bi_coletor`. |
| `a leitura do ERP falhou (nova tentativa em 10 min)` | O banco estava fora do ar ou recusou a conexão. Ele tenta de novo sozinho (10, 20, 40 e depois a cada 60 minutos). Se continuar com o banco no ar, rode o teste de conexão (abaixo). |
| `no permission for read/select access to TABLE ...` | O usuário de leitura perdeu a permissão numa tabela (costuma acontecer quando uma atualização do ERP recria a tabela). Rode de novo as permissões (veja [Usuário de leitura no Firebird](#usuário-de-leitura-no-firebird)). |
| `não foi possível enviar ao VPS: sem conexão` | A máquina ficou sem internet ou o site está fora do ar. Ele guarda o que leu e manda sozinho quando a conexão voltar. |
| `o relógio do computador que envia está mais de 15 min diferente do VPS` | Acerte a hora da máquina do coletor. |
| `assinatura inválida` | A chave do coletor e a do site ficaram diferentes (veja [Trocar a chave de envio](#trocar-a-chave-de-envio)). |
| `coletor parado até o config.ini ser corrigido` | O `config.ini` tem um valor errado; a mensagem diz qual. Corrigiu, ele volta sozinho em até 20 segundos. |
| `a batida passou de 30 min e foi encerrada` | A leitura travou e o coletor a encerrou (o banco desfaz a conexão). Ele espera 10 minutos e tenta de novo (20, 40 e depois 60, se repetir); se repetir, chame quem instalou. |
| `pedido N do site recusado` | Um administrador clicou em Sincronizar agora e a última leitura tinha terminado há menos de `intervalo_pedido_min` minutos. A página mostra o motivo; nada a fazer. |

O teste de conexão confere tudo de uma vez e não manda nada ao site:

```bash
cd /opt/bi-coletor && docker compose run --rm coletor python coletor.py --testar
```

Para ler o ERP e enviar na hora, fora do horário marcado: o botão **Sincronizar agora** da página Sincronização do
site (administrador) ou, na máquina do coletor, `docker exec bi_coletor python coletor.py --agora`.

### Voltar para a cópia (a reserva)

Se o coletor ficar parado por muito tempo, o jeito antigo continua funcionando:

1. Pare o coletor: `docker stop bi_coletor`.
2. No `config.ini` do PC, em `[publicacao]`, ponha de volta `enviar_para = https://bi.maisvida.cloud`.
3. Siga [Atualizar os dados de vendas](#atualizar-os-dados-de-vendas-todo-dia).

**Nunca os dois ao mesmo tempo.** O site troca os números pelo pacote que chegar por último, sem olhar a data: com o
coletor no ar, um envio do PC com a cópia de ontem poria os números de ontem por cima dos de hoje. Por isso, com o
coletor ligado, a linha `enviar_para` do PC fica vazia.

## Usuários e configurações do site

O site e o painel do PC têm **cadastros separados**, cada um no banco de dados da sua máquina. O que muda num não
muda no outro.

| Quero... | Onde fazer |
|---|---|
| Dar acesso a alguém, escolher as páginas e os vendedores que a pessoa vê (em todas as páginas) ou bloquear um acesso | No site, página **Usuários** (só administradores) |
| Mudar regras: grupo de cada vendedor e produto, motivos de devolução, feriados; as abas de Metas de cada pessoa | No site, página **Metas** › botão **Configurar** (só administradores) |
| Escolher os vendedores que entram nas projeções | No site, página **Projeções** › botão **Configurar** (só administradores) |
| Ver o uso e o custo do assistente | No site, página **Assistente** › botão **Configurar** (só administradores) |
| Trocar a minha senha | No site, menu com o seu nome (canto superior direito) › Trocar minha senha |

Os acessos do site começaram, em 15/10/2026, como cópia dos do PC (mesmos logins e senhas).

---

## Parte técnica (para quem cuida do servidor)

### Onde está cada coisa

O servidor (`187.127.54.201`, Ubuntu 24.04, acesso por `ssh root@187.127.54.201`) também roda o app de promotoria
(`estoque.maisvida.cloud`), a Evolution API e a API do RAG. Não mude fuso, firewall nem portas do servidor: os
outros sistemas dependem deles.

| O quê | Onde |
|---|---|
| Painel: código, `config.ini` (modo vps, a chave de envio, a chave da API do Assistente e a senha do banco), `banco.env`, `dados/`, `logs/` (e, só como cópia, `usuarios.json` e `config_*.json`, de antes do banco) | `/opt/bi-mais-vida` |
| Container `bi_metas` (Python 3.12, usuário 10001, até 1 GB, horário de Brasília) | `/opt/bi-mais-vida/deploy/docker-compose.yml` |
| Container `bi_banco` (PostgreSQL 18, até 256 MB; só o painel enxerga), com os usuários, as regras, as conversas e o uso do Assistente. Os dados ficam no volume Docker `bi-mais-vida_bi_banco_dados` | `/opt/bi-mais-vida/deploy/docker-compose.yml` |
| Cópias de segurança do banco (uma por dia, 14 dias) | `/opt/backups/bi-banco/` |
| HTTPS de `bi.maisvida.cloud`, encaminhado para `bi_metas:8050` | bloco no fim de `/opt/app-promotoria/Caddyfile` (container `estoque_caddy`) |
| Rede que liga o Caddy ao painel | `app-promotoria_estoque_network` |

O painel não abre porta para a internet: só o Caddy fala com ele, pela rede Docker. O banco também não: só o
painel fala com ele, por uma rede Docker interna.

### Comandos do dia a dia

No servidor:

```bash
cd /opt/bi-mais-vida/deploy
docker compose ps                  # está rodando?
docker compose logs --tail 50      # últimas mensagens (recebimentos, logins, erros)
docker compose restart             # reiniciar (ex.: depois de mudar o config.ini)
```

### Publicar uma versão nova do código

O PC e o servidor rodam o mesmo código, então atualize os dois. No PC, abra o PowerShell na pasta do projeto
(`C:\Users\Micro\Desktop\BI MAIS VIDA\bi-mais-vida`) e rode:

```powershell
# 1. Cópia de segurança do banco e da pasta do servidor
ssh root@187.127.54.201 'bash /opt/bi-mais-vida/deploy/backup_banco.sh && cp -a /opt/bi-mais-vida /opt/bi-mais-vida.bak-$(date +%Y%m%d-%H%M)'

# 2. Enviar o código
scp -r app.py bi web deploy root@187.127.54.201:/opt/bi-mais-vida/

# 3. Acertar o dono dos arquivos e reiniciar
ssh root@187.127.54.201 'chown -R 10001:10001 /opt/bi-mais-vida && cd /opt/bi-mais-vida/deploy && docker compose up -d --build && docker compose restart'
```

O código entra no container como volume (`..:/app`). Se só o código mudou, a imagem fica igual e o `up` não
recria o container: é o `restart` que faz o painel carregar a versão nova (confira em `docker compose ps` que
o tempo de "Up" voltou a poucos segundos).

Depois, feche e abra o painel do PC (`iniciar.bat`).

**Não envie** `config.ini`, `banco.env`, `dados/` nem `logs/`. No servidor, esses arquivos são diferentes dos do PC:
lá estão as chaves e a senha do banco. Os acessos e as regras salvas no site ficam no banco do site, que o envio do
código não toca.

O passo 1 faz duas cópias: a do banco PostgreSQL (`backup_banco.sh`, em `/opt/backups/bi-banco/`, porque o banco
fica num volume do Docker, fora da pasta) e a da pasta. Se a versão nova mudar tabelas (arquivo novo em
`bi/migracoes/`), as mudanças são aplicadas quando o painel reinicia, e o log mostra `migrações aplicadas agora: ...`.

Se algo der errado, volte para as duas cópias de segurança. O código antigo pode não entender as tabelas novas, então
o banco volta junto. O `docker compose down` não apaga o banco (só `down -v` apagaria; nunca use `-v`):

```bash
cd /opt/bi-mais-vida/deploy && docker compose down
rm -rf /opt/bi-mais-vida && mv /opt/bi-mais-vida.bak-AAAAMMDD-HHMM /opt/bi-mais-vida
cd /opt/bi-mais-vida/deploy && docker compose up -d banco
docker exec -i bi_banco pg_restore -U bi -d bi --clean --if-exists < /opt/backups/bi-banco/bi-AAAA-MM-DD.dump
docker compose up -d --build
```

O dump do dia é o que o passo 1 acabou de gravar (se a cópia diária das 00:30 rodar depois da publicação, ela grava
por cima no mesmo arquivo do dia: nesse caso use o do dia anterior, ou copie o dump para outro nome logo depois do
passo 1).

### Assistente (chave da API da Anthropic)

O Assistente chama a API da Anthropic a partir do servidor. A chave é cobrada por uso (é separada da assinatura do
Claude) e fica só no `config.ini` do servidor:

1. No Console da Anthropic (platform.claude.com › API keys), crie uma chave para o painel. Ponha um limite de
   gasto mensal na conta.
2. No servidor, `nano /opt/bi-mais-vida/config.ini` e acrescente no fim:

   ```ini
   [ia]
   chave = sk-ant-...
   ```

   Os outros ajustes (modelo, esforço, limites e preços) têm padrão em `config.exemplo.ini` e só precisam entrar
   aqui se forem diferentes.
3. `cd /opt/bi-mais-vida/deploy && docker compose restart`.

O pacote `anthropic` vem na imagem (`deploy/Dockerfile`). Na primeira publicação desta versão, o
`docker compose up -d --build` do passo 3 de [Publicar uma versão nova do código](#publicar-uma-versão-nova-do-código)
refaz a imagem com ele.

O que acompanhar:

- **Memória:** os dados de cada acesso ficam na memória enquanto ele usa o assistente. O de todos os vendedores
  (uns 60 MB) tem vaga própria e fica carregado, porque a página Gestão usa ele sempre; além dele, até 2 acessos ao
  mesmo tempo (`recortes` em `[ia]`). Confira com `docker stats bi_metas`; o limite do container é 1 GB (era
  512 MB até 24/11/2026, e o painel batia no teto). Para ver se ele bate no teto, o `docker stats` não basta:
  `docker exec bi_metas sh -c 'cat /sys/fs/cgroup/memory.peak; grep "^max " /sys/fs/cgroup/memory.events'` mostra o
  maior uso desde que o container subiu e quantas vezes ele chegou ao limite. Se apertar, use `recortes = 1`.
- **Perguntas longas:** uma pergunta pode levar até uns 100 s (`tempo_total`). O `reverse_proxy` do Caddy não tem
  tempo limite de resposta por padrão, então o Caddyfile não precisa mudar. Mesmo assim, depois de publicar, faça
  uma pergunta que exija várias consultas e confira que a resposta chega.
- **Registro:** a tabela `assistente_perguntas` do banco, uma linha por pergunta, com tokens e custo estimado. A
  página Assistente › Configurar › Uso e custo resume os últimos 30 dias.

### Banco de dados (PostgreSQL)

O que o painel cria fica num PostgreSQL só dele, o container `bi_banco`: usuários, regras salvas nas páginas,
conversas e uso do Assistente, as campanhas, os objetivos e o histórico da página Gestão (migrações `007_gestao.sql`,
`008_indicadores.sql`, `009_gestao_equipe.sql` e `012_base_periodo.sql`) e os dias de atendimento das áreas
comerciais.

- **Rede:** o banco fica numa rede Docker interna (`interno`) que só o painel enxerga. Ele não tem porta aberta para
  a internet e não fala com o app de promotoria.
- **Dados:** ficam no volume Docker `bi-mais-vida_bi_banco_dados`, fora de `/opt/bi-mais-vida`. Por isso o `chown`
  e o rollback do deploy não mexem neles.
- **Tabelas:** são criadas e atualizadas pelo próprio painel quando ele sobe, a partir de `bi/migracoes/`. Não é
  preciso rodar nada à mão.
- **Se o banco cair:** ninguém entra no site (a tela de login avisa que o banco está fora do ar), mas os dados que o
  PC manda continuam chegando. O painel volta sozinho quando o banco responder.

#### Primeira instalação

Faça uma vez, antes de publicar a primeira versão que traz o banco:

1. Criar a senha do banco, no servidor:

   ```bash
   cd /opt/bi-mais-vida
   echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" > banco.env
   chmod 600 banco.env
   cat banco.env    # copie a senha para o passo 2
   ```

2. `nano /opt/bi-mais-vida/config.ini` e acrescentar no fim (porta, banco e usuário têm padrão: 5432, bi, bi):

   ```ini
   [postgres]
   host = bi_banco
   senha = A_MESMA_SENHA_DO_BANCO_ENV
   ```

3. Publicar o código como em [Publicar uma versão nova do código](#publicar-uma-versão-nova-do-código). O
   `docker compose up -d --build` faz três coisas:
   - cria o `bi_banco`;
   - refaz a imagem do painel com o pacote `psycopg`;
   - sobe o painel depois que o banco estiver pronto.
4. Conferir:
   - `docker compose ps` mostra o `bi_banco` como `healthy`;
   - `docker compose logs bi --tail 30` tem a linha `banco de dados bi@bi_banco:5432/bi pronto (migrações aplicadas agora: 001_conversas)`;
   - no site, faça uma pergunta no Assistente, recarregue a página e veja a conversa na lista.
5. Instalar a cópia de segurança diária (abaixo).

A senha só é lida pelo Postgres na primeira vez, quando ele cria o banco. Para trocá-la depois, troque no banco
(`docker exec -it bi_banco psql -U bi -d bi -c "ALTER USER bi PASSWORD 'nova'"`), no `banco.env` e no `config.ini`,
e reinicie o painel.

#### Cópia de segurança

O `deploy/backup_banco.sh` grava uma cópia (`pg_dump`) por dia em `/opt/backups/bi-banco/` e apaga as de mais de
14 dias. Para instalar, rode `crontab -e` e acrescente a linha abaixo (03:30 no horário do servidor, que é UTC;
00:30 em Brasília):

```
30 3 * * * bash /opt/bi-mais-vida/deploy/backup_banco.sh >> /var/log/bi-banco-backup.log 2>&1
```

Rode uma vez à mão para conferir: `bash /opt/bi-mais-vida/deploy/backup_banco.sh`.

Para conferir se uma cópia abre, sem mexer no banco do site:

```bash
docker exec bi_banco createdb -U bi teste_restauracao
docker exec -i bi_banco pg_restore -U bi -d teste_restauracao < /opt/backups/bi-banco/bi-AAAA-MM-DD.dump
docker exec bi_banco psql -U bi -d teste_restauracao -c "select count(*) from conversas"
docker exec bi_banco dropdb -U bi teste_restauracao
```

Para voltar o banco do site para uma cópia (perde o que foi gravado depois dela):

```bash
docker exec -i bi_banco pg_restore -U bi -d bi --clean --if-exists < /opt/backups/bi-banco/bi-AAAA-MM-DD.dump
cd /opt/bi-mais-vida/deploy && docker compose restart bi
```

#### Versão que trouxe os usuários e as regras para o banco

Na primeira subida dessa versão, o painel cria as tabelas novas e importa os arquivos da pasta: `usuarios.json`,
`config_metas.json`, `config_projecoes.json` e `logs/assistente-*.jsonl`. O log mostra, por exemplo:

```
migração: 5 usuários importados de usuarios.json
migração: regras de metas importadas de config_metas.json
banco de dados bi@bi_banco:5432/bi pronto (migrações aplicadas agora: 002_usuarios, …, 006_conversas_por_usuario)
```

Depois disso:

- Todos entram de novo uma vez, porque o cookie de sessão mudou. As senhas são as mesmas.
- As conversas do Assistente continuam com os mesmos donos. Conversas de logins que não existem mais são apagadas, e
  o log diz quantas.
- Os arquivos ficam na pasta só como cópia. Mudar um deles não muda mais nada.
- Se o `usuarios.json` não estiver na pasta e já houver conversas, a migração para com
  `nenhum usuário foi importado`, e o login mostra que a atualização das tabelas falhou. Nada é apagado. Ponha o
  arquivo de volta e reinicie o painel.

#### Versão dos indicadores das campanhas (migração 008)

Esta versão troca as 4 métricas das campanhas por tipos (positivação, mix médio, efetividade, frequência, preço médio
e Personalizada) e passa a ler os **pedidos de venda** do ERP, para a efetividade.

- **Ordem:** pode atualizar o PC antes ou depois do site. O site com o código anterior ignora a tabela de pedidos no
  pacote; o site novo sem ela mostra a efetividade sem números, com o aviso "os pedidos de venda ainda não chegaram",
  até o PC mandar.
- **No PC:** ao abrir a versão nova, o painel lê o banco do ERP de novo uma vez (etapa "Lendo pedidos de venda") e
  manda ao site. Se a leitura dos pedidos falhar, o resto do painel segue normal; o log mostra "não deu para ler os
  pedidos de venda", e ele tenta de novo na próxima cópia do banco.
- **A migração 008** converte as campanhas que já existem (faturamento, volume e mix viram Personalizada, com os
  mesmos números) e cria as tabelas `campanha_produtos` e `areas_atendimento`. Esta última já vem com as 84 áreas da
  planilha "Dia de Atendimento Areas Comerciais.xlsx". Ensaie a migração antes de publicar, como nas outras com
  dados.
- **Voltar atrás:** depois da 008, o código anterior não entende as campanhas convertidas. Voltar exige restaurar a
  cópia do banco feita antes da publicação, não só a pasta.
- **Depois de publicar:** o administrador abre Gestão › Configurar › Dias de atendimento no site e completa as áreas
  pendentes (o PC e o site têm cada um a sua tabela, e vale a do site).

#### Versão da Gestão da equipe (migração 009)

Esta versão troca o quadro kanban de campanhas pela Gestão da equipe: ações por vendedor (com base, alvo e resultado
congelado), objetivos da região e o histórico interno de cada vendedor. Só o administrador lança e muda; quem tem a
página acompanha os vendedores do acesso.

- **Ordem:** pode atualizar o PC antes ou depois do site: os dados que o PC manda não mudaram.
- **A migração 009** só acrescenta colunas (`tipo`, `regiao`, `alvo_tipo`, a janela da base, o resultado e a
  `versao`) e a tabela `gestao_eventos`. Campanhas de antes, sem região, ficam arquivadas (no PC e no site não havia
  nenhuma). Ensaie a migração antes de publicar, como nas outras com dados.
- **Voltar atrás:** depois da 009, o código anterior não entende as ações. Voltar exige restaurar a cópia do banco
  feita antes da publicação, não só a pasta.
- **Depois de publicar:** o administrador confere em Gestão › Configurar quem acompanha quais vendedores (o acesso
  de cada pessoa continua o mesmo de antes).

#### Versão da base por período fechado (migração 012)

Na tela, "ação" volta a se chamar **campanha**. A base de cada vendedor passa a ser um período fechado escolhido no
formulário (semana, quinzena, mês, trimestre, semestre ou ano, o último antes do início). A meta fica com dois tipos:
Número (o valor a atingir) e Percentual (a base + X%). Os cards dos vendedores mostram só as campanhas em vigor,
coloridas pelo % da meta, e o card da campanha ganha a barra da meta.

- **Ordem:** pode atualizar o PC antes ou depois do site: os dados que o PC manda não mudaram.
- **A migração 012** só acrescenta a coluna `base_periodo` em `campanhas` (vazia nas campanhas que já existem, que
  continuam com a base do mesmo tamanho, logo antes do início). Ensaie antes de publicar, como nas outras.
- **Voltar atrás:** o código anterior ignora a coluna. As campanhas lançadas na versão nova mantêm a base gravada, mas
  lá Prorrogar e Encerrar voltam a medir a base do mesmo tamanho, logo antes.
- **Assistente:** a ferramenta `propor_acao` ganhou o parâmetro `base` e o `alvo_tipo` só aceita `fixo` e `pct`.
  Depois de publicar, confira com uma pergunta curta de dentro do container (o modelo do VPS pode ser outro).

#### Versão da cobertura com o histórico da carteira (migração 016)

A positivação ganha a **% da base** (a cobertura, mês a mês) e a opção de meta em % da base; a "Cobertura da carteira"
sai da Personalizada. O PC passa a registrar o **histórico da carteira** a cada extração (`bi/carteira.py`) e manda as
tabelas `clientes_vigencias` e `carteira_retratos` dentro do cache.

- **Ordem:** pode publicar o site antes. Sem as tabelas no cache, a cobertura dos meses desde outubro/2026 fica
  "aguardando" (a base não é gravada com a planilha no lugar do histórico); os meses de antes saem da planilha METAS.
- **No PC, antes de reabrir o painel com a versão nova:** a semeadura (os retratos de 15/09 e 19/10/2026) tem de entrar
  antes da primeira extração, porque o registro recusa um dia anterior ao último. Ela aplica a 016 no banco do PC e
  lê o dump e a cópia de 19/10 só para leitura. Depois, o painel extrai de novo uma vez sozinho (cache sem a carteira)
  e manda ao site.
- **A migração 016** cria as duas tabelas e as colunas `base_cobertura` e `resultado_cobertura` em
  `campanha_vendedores`. As bases já gravadas de positivação ganham só a cobertura na leitura seguinte, sem mudar a
  base nem a meta. Ensaie antes de publicar, como nas outras.
- **Sem o banco do PC:** a extração segue e leva o histórico do cache anterior (o log diz "não deu para registrar a
  carteira"). Se o banco do PC se perder, o histórico volta do cache na extração seguinte. Mesmo assim, agende a
  cópia de segurança do PC (abaixo): o histórico nasce lá.
- **Voltar atrás:** o código anterior ignora as tabelas e as colunas novas, mas lê uma campanha lançada com a meta em
  % da base como positivação em clientes (com a base em % gravada): arquive ou exclua essas antes de voltar.
- **Assistente:** `propor_acao` ganhou `meta_em` (clientes ou pct_base) e não oferece mais a forma `pct_carteira`.

#### A % da base com a lista do início (migração 017)

A cobertura passa a dividir pelos clientes ativos da carteira **no início** da campanha. É uma lista que não muda:
quem entra ou volta depois não conta nos ativos, e quem sai continua. O numerador são todos os clientes que o vendedor
atendeu. Na base de trimestre, semestre ou ano, cada mês usa os ativos do seu 1º dia.

- **A migração 017** não cria nada. Nas positivações ainda sem resultado congelado, ela apaga a cobertura gravada com a
  regra da 016, que volta medida na leitura seguinte. Na meta em % da base, a base inteira volta a "aguardando", com o
  retrato dos eventos, como na 014. As campanhas congeladas ficam como estão. Ensaie antes de publicar.
- **Voltar atrás:** o código da 016 mede a cobertura de novo só onde ela estiver vazia. Para recalcular com a regra
  antiga, rode a 017 de novo no banco antes de voltar.

#### Tarefas na agenda (migração 020)

A agenda do topo da Gestão ganha as **tarefas**: prazo, participantes (com ou sem autonomia) e subtarefas para cada um.

- **Ordem:** pode atualizar o PC antes ou depois do site: os dados que o PC manda não mudaram.
- **A migração 020** só cria as tabelas `agenda_tarefas`, `agenda_tarefa_pessoas` e `agenda_subtarefas`; as
  atividades ficam como estão.
- **Voltar atrás:** o código anterior ignora as tabelas novas (as tarefas somem da agenda e voltam com a versão nova).

#### Kanban e justificativa do atraso nas tarefas (migrações 021 e 022)

O formulário da agenda passa a abrir em tela cheia, os dias se escolhem em quadradinhos, as tarefas ganham o kanban
(A fazer, Fazendo e Concluída) e o atraso de uma tarefa ou subtarefa pode ser justificado.

- **Ordem:** pode atualizar o PC antes ou depois do site: os dados que o PC manda não mudaram.
- **A migração 021** só acrescenta a coluna `iniciada_em` (vazia) em `agenda_tarefas` e `agenda_subtarefas`: tudo o
  que já existe começa em A fazer (ou Concluída, se já foi concluído).
- **A migração 022** só acrescenta as colunas da justificativa (`justificativa`, vazia, e `justificada_em`; na
  subtarefa, também `justificada_por`).
- **Voltar atrás:** o código anterior ignora as colunas novas (quem estava em Fazendo aparece só como aberta, e as
  justificativas ficam guardadas sem aparecer).

#### Situação da tarefa por qualquer participante (migração 023)

Qualquer pessoa da tarefa muda a situação dela (arrasta no kanban, conclui e reabre), não só quem criou.

- **Ordem:** pode atualizar o PC antes ou depois do site: os dados que o PC manda não mudaram.
- **A migração 023** só acrescenta `concluida_por` (vazia) em `agenda_tarefas`; as tarefas concluídas antes dela
  ficam sem quem concluiu.
- **Voltar atrás:** o código anterior ignora a coluna nova e volta a deixar só quem criou mudar a situação.

#### Sugestão de Metas (migração 024)

A página nova **Sugestão de Metas** sugere a meta do mês seguinte de cada vendedor, por produto (as páginas de sugestão
do Power BI), com a configuração própria e a ferramenta `sugestao_metas` no Assistente.

- **Ordem:** pode atualizar o PC antes ou depois do site: os dados que o PC manda não mudaram (a página usa as vendas
  por cliente do cache, a METAS.xlsx e os dias de atendimento das áreas, que já chegam ao site).
- **A migração 024** só troca o CHECK de `regras.nome` para aceitar `'sugestao'`; nenhuma regra existente muda.
- **Depois de publicar:** os administradores já veem a página; para os outros, marque a página em Usuários (os
  vendedores seguem o acesso de Metas). Em Configurar › Faturamentos por área, confira as áreas "fica fora" e o prazo do
  faturamento contra o dia que as vendas mostram.
- **Voltar atrás:** o código anterior ignora as regras com nome `sugestao` (ficam guardadas) e o CHECK novo não o atrapalha.

#### Aprovação de metas (migração 025)

A aba **Aprovação de metas** (Sugestão de Metas › Configurar) grava as metas aprovadas na tabela nova `metas_aprovadas`, e o
painel de Metas passa a usar a aprovada no lugar das linhas das planilhas daquele vendedor e mês.

- **Ordem:** só o site precisa da versão nova. Os dados que o PC manda não mudaram, e as planilhas continuam chegando
  como antes.
- **A migração 025** só cria a tabela `metas_aprovadas` e o índice; nada existente muda. Ensaie em BEGIN/ROLLBACK como as
  outras.
- **Depois de publicar:** sem nenhuma aprovação, o painel de Metas fica igual (só as planilhas). Aprovar no site não muda o
  painel do PC, que tem o próprio banco.
- **Voltar atrás:** o código anterior não lê a tabela (ela fica guardada) e volta a mostrar só as planilhas.

#### Horário com fim, horário ocupado e atividade de vários dias (migração 026)

Na agenda, a atividade ganha o fim do horário e pode ficar com o **horário ocupado** (ninguém marca outra coisa para a
pessoa nele: nem ela, nem quem cria tarefas), e a **Única** aceita o último dia (aparece em todos os dias do início ao
fim).

- **Ordem:** pode atualizar o PC antes ou depois do site: os dados que o PC manda não mudaram.
- **A migração 026** acrescenta `hora_fim` (vazia) e `ocupado` (falso) em `agenda_atividades`, com os CHECKs, e troca
  o CHECK do `fim` para aceitar a Única com o último dia. As atividades existentes ficam como estavam.
- **Voltar atrás:** nada muda no banco. O código anterior ignora `hora_fim` e `ocupado` (o horário deixa de ser
  conferido) e mostra a Única de vários dias só no primeiro dia.

#### Justificativa obrigatória, com histórico (migração 027)

Tarefa ou subtarefa vencida e ainda aberta bloqueia o painel de quem responde por ela até ele justificar e, se
continuar atrasada, pede de novo a cada 24 horas. As justificativas viram um histórico (tabela nova
`agenda_justificativas`), e o prazo com horário passa a vencer no horário, não no dia seguinte.

- **Ordem:** pode atualizar o PC antes ou depois do site: os dados que o PC manda não mudaram.
- **A migração 027** cria `agenda_justificativas`, copia para ela as justificativas que existem (com o prazo de agora
  e o dia em que foram escritas) e **tira as colunas** `justificativa` e `justificada_em` de `agenda_tarefas` e de
  `agenda_subtarefas`, e `justificada_por` de `agenda_subtarefas`. Ensaie em BEGIN/ROLLBACK, como as outras.
- **Depois de publicar:** quem tem tarefa ou subtarefa vencida e aberta é bloqueado no primeiro acesso até justificar;
  uma justificativa de antes com mais de 24 horas, de item ainda aberto, é pedida de novo. Vale avisar a equipe
  antes de publicar.
- **Voltar atrás:** o código anterior lê as colunas que a 027 tirou: é preciso restaurar o dump de antes da
  publicação (as justificativas escritas depois dela se perdem).

#### Notificações, o sino (migração 028)

Quem tem a página Gestão ganha o **sino** no topo, com o que acontece nas tarefas da agenda (incluído numa tarefa,
subtarefa nova, prazo mudado, vence em breve, venceu, concluída, justificativa enviada).

- **Ordem:** pode atualizar o PC antes ou depois do site: os dados que o PC manda não mudaram.
- **A migração 028** só cria a tabela `notificacoes` e o índice; nada existente muda. Ensaie em BEGIN/ROLLBACK, como
  as outras.
- **Depois de publicar:** o sino começa vazio. Os avisos de ação aparecem a partir das ações seguintes; os de prazo
  nascem no primeiro acesso de cada pessoa ("venceu" só para os prazos dos últimos 7 dias).
- **Voltar atrás:** o código anterior não lê a tabela (ela fica guardada) e o sino some.

#### Reanálises de crédito (migração 029)

Na Reavaliação de Crédito, depois do parecer de um limite novo, quem tem a página registra o limite e o prazo liberados
e a justificativa, e o painel grava junto o retrato do cliente (tabela nova `credito_reanalises`). O Assistente de quem
tem a página lê as reanálises (ferramenta `reanalises_credito`).

- **Ordem:** só o site precisa da versão nova (as reanálises ficam só nele). Os dados que o PC manda não mudaram; o PC
  pode atualizar antes ou depois e só cria a tabela, vazia.
- **A migração 029** só cria a tabela `credito_reanalises` e o índice; nada existente muda. Ensaie em BEGIN/ROLLBACK,
  como as outras.
- **Depois de publicar:** a página mostra "Nenhuma reanálise registrada" até a primeira. Confira o Assistente com uma
  chamada curta à API de dentro do container (o modelo do site é outro que o do PC). A ferramenta nova não é strict:
  strict, a gramática passava do limite da API, que recusava todo pedido.
- **Voltar atrás:** o código anterior não lê a tabela (ela fica guardada) e o registro some da página.

#### Título longo da subtarefa e partes minimizadas na Gestão (migração 030)

Na agenda, o título da subtarefa aceita até 2000 caracteres (antes, 120). Na Gestão, cada parte (agenda, objetivos,
campanhas, equipe) ganha o − que a deixa só com o título, e a barra de cima ganha o Minimizar tudo.

- **Ordem:** pode atualizar o PC antes ou depois do site: os dados que o PC manda não mudaram.
- **A migração 030** só troca o CHECK do título em `agenda_subtarefas` (de 120 para 2000 caracteres); nada existente
  muda. Ensaie em BEGIN/ROLLBACK, como as outras.
- **Depois de publicar:** quem tinha a agenda recolhida (só a faixa de dias) passa a vê-la só com o título; o + mostra
  de novo.
- **Voltar atrás:** o CHECK novo não atrapalha o código anterior, que mostra as subtarefas de título longo mas recusa
  salvar a tarefa enquanto alguma passar de 120 caracteres (é preciso encurtar).

#### Google Agenda, só leitura (migração 031)

Cada pessoa conecta as agendas do Google dela pelo endereço secreto no formato iCal; os eventos aparecem na agenda da
Gestão e os marcados como Ocupado travam o horário dela para as tarefas dos outros (veja o README, "Google Agenda"). O
BI só lê: nada é escrito no Google. É o primeiro trabalho que o servidor faz sozinho de tempos em tempos: a thread
`google` relê cada agenda a cada 10 minutos, baixando de `calendar.google.com`.

- **Ordem:** só o site precisa da versão nova (a leitura liga onde há a chave de `[google]`, e só o site terá). Os dados
  que o PC manda não mudaram; o PC pode atualizar antes ou depois e só cria as tabelas, vazias.
- **Pacotes novos:** `icalendar`, `recurring-ical-events`, `x-wr-timezone` e `cryptography`, na linha `RUN pip install`
  do `deploy/Dockerfile` (e no `requirements.txt`). O `docker compose up -d --build` do passo 3 de
  [Publicar uma versão nova do código](#publicar-uma-versão-nova-do-código) refaz a imagem com eles (o servidor precisa
  de internet para baixar). Para conferir que a imagem nova está no ar:
  `docker exec bi_metas python -c "import icalendar, recurring_ical_events, cryptography"`.
- **A chave:** gere uma chave nova (no PC, `python app.py --gerar-chave`; não use a de `[publicacao]`) e, no servidor,
  `nano /opt/bi-mais-vida/config.ini` e acrescente no fim:

  ```ini
  [google]
  chave = ...
  ```

  Ela cifra os endereços secretos que as pessoas colam (cada endereço dá acesso de leitura à agenda inteira). Fica
  fora do banco e das cópias de segurança dele; trocar a chave obriga cada pessoa a colar o endereço de novo. Dá para
  publicar primeiro sem a chave (a janela do Google avisa que a leitura está desligada) e acrescentar depois, com um
  `docker compose restart`.
- **A migração 031** só cria as tabelas `google_agendas` e `google_eventos` e o índice; nada existente muda. Ensaie em
  BEGIN/ROLLBACK, como as outras.
- **Depois de publicar:** o log mostra `031_google_agenda` e "leitura do Google Agenda ligada". Conecte uma agenda de
  verdade e confira a primeira leitura, um evento Ocupado recusando a tarefa de outro usuário e o Disponível passando.
  Acompanhe a memória durante as leituras (`docker stats bi_metas`; o arquivo do Google traz o histórico inteiro da
  agenda, e o painel corta o que é antigo antes de interpretar) e confira que nenhum endereço foi para o log:
  `docker compose logs bi | grep -c private-` tem de dar 0.
- **Voltar atrás:** tirar a chave de `[google]` e `docker compose restart` desliga a leitura (nada do Google aparece
  nem trava). O código anterior não lê as tabelas (elas ficam guardadas): não precisa restaurar o banco.

#### Google Agenda pelo login com o Google (migração 032)

A conexão deixa de ser pelo endereço secreto no formato iCal e passa a ser o **login com o Google** (OAuth, só a
permissão `calendar.readonly`): a pessoa clica em **Entrar com o Google**, escolhe a conta e autoriza; o BI guarda a
autorização cifrada e lê as agendas que ela ligar pela API do Google Agenda (veja o README, "Google Agenda"). O app
fica **sem a verificação do Google**: cada pessoa vê uma vez o aviso "O Google não verificou este app" (Avançado ›
Acessar bi.maisvida.cloud), e o Google limita o app a 100 pessoas, o que sobra para a equipe.

- **O projeto no Google Cloud (uma vez, com uma conta Google da empresa, não de um funcionário):**
  1. Em console.cloud.google.com, no seletor de projetos, **Novo projeto** › "BI Mais Vida".
  2. **APIs e serviços › Biblioteca** › "Google Calendar API" › **Ativar**.
  3. **Google Auth Platform** (ou "Tela de permissão OAuth") › **Começar**: nome do app "BI Mais Vida", o e-mail de
     suporte, público **Externo**, o e-mail de contato › **Criar**. Depois, em **Branding**: página inicial
     `https://bi.maisvida.cloud/`, política de privacidade `https://bi.maisvida.cloud/privacidade.html` (a página
     web/privacidade.html, aberta sem login) e o domínio autorizado `maisvida.cloud`. Sem eles, o **Publicar app** do
     passo 5 fica bloqueado.
  4. **Acesso a dados** › **Adicionar ou remover escopos** › `https://www.googleapis.com/auth/calendar.readonly` ›
     **Atualizar** › **Salvar**.
  5. **Público** › **Publicar app** › confirmar ("Em produção"). No modo de teste, a autorização vence a cada 7 dias e
     cada pessoa teria de entrar de novo toda semana.
  6. **Clientes** › **Criar cliente** › tipo **Aplicativo da Web**; em **URIs de redirecionamento autorizados**,
     `https://bi.maisvida.cloud/api/agenda/google/retorno` › **Criar**. Baixe o JSON na hora: o segredo do cliente só
     aparece nesse momento.
- **No servidor:** em `/opt/bi-mais-vida/config.ini`, na seção `[google]` (que já tem a `chave`), acrescente o
  `cliente_id` e o `cliente_segredo` do JSON. O endereço de retorno já vem certo no código (`retorno =` só se o site
  mudar de endereço). Sem os dois, a janela do Google avisa que falta configurar o login, e nada do Google aparece nem
  trava. Depois de mudar, `docker compose restart`.
- **Pacotes:** saem `icalendar`, `recurring-ical-events` e `x-wr-timezone`; fica o `cryptography`. A imagem é refeita
  no `up -d --build` de sempre.
- **A migração 032** cria `google_contas` e muda `google_agendas` (sai o endereço; entram a conta, se é a principal e se
  está ligada). As agendas conectadas pelo endereço secreto **saem, com os eventos**: elas não servem para a leitura
  nova, e cada pessoa entra com o Google de novo. Antes de publicar, `SELECT count(*) FROM google_agendas` mostra
  quantas são (em 29/10/2026, nenhuma). Ensaie em BEGIN/ROLLBACK, como as outras.
- **Depois de publicar:** o log mostra `032_google_login` e "leitura do Google Agenda ligada". Entre com uma conta de
  verdade e confira a primeira leitura, ligar uma segunda agenda, um evento Ocupado recusando a tarefa de outro
  usuário e o Disponível passando. Nenhuma autorização vai para o log (as do Google começam com `ya29.` e `1//`):
  `docker compose logs bi | grep -c 'ya29\.\|1//'` tem de dar 0.
- **Voltar atrás:** tirar `cliente_id` e `cliente_segredo` (ou a `chave`) e `docker compose restart` desliga a leitura.
  O código anterior não sabe ler as tabelas novas: para voltar a ele, restaure o banco de antes junto com a pasta.

#### Premiações (migração 034)

A página nova **Premiações** traz as páginas "Premiacao Vendedores" e "Premiacao Supervisores" do Power BI, com abas, e a
configuração própria (faixas, pesos, metas e nomes dos supervisores).

- **Ordem:** qualquer uma, mas a página só fica completa com as duas pontas. O site mostra a página assim que recebe o
  código. Os **brindes** (tabela nova `brindes_clientes_itens` do cache) só chegam depois que o painel do PC roda o código
  novo: feche e abra o `iniciar.bat`, e a primeira extração lê os brindes e manda ao site. Até lá, a aba Supervisores
  avisa e conta sem eles. O código anterior do site aceita o cache com a tabela nova (ignora o que não conhece).
- **A migração 034** só troca o CHECK de `regras.nome` para aceitar `'premiacoes'`; nenhuma regra existente muda.
- **Depois de publicar:** os administradores já veem a página; para os outros, marque a página em Usuários (os vendedores
  seguem o acesso de Metas; a aba Supervisores só aparece para quem vê todos os vendedores).
- **Voltar atrás:** o código anterior ignora as regras com nome `premiacoes` (ficam guardadas), o CHECK novo e a tabela de
  brindes do cache.

#### Premiações – aba Comissão (sem migração)

A aba **Comissão** das Premiações calcula a comissão dos vendedores das equipes BA e ES: a comissão gravada no ERP em
cada venda, menos as devoluções e os brindes danificados e vencidos.

- **Ordem:** qualquer uma; não há migração.
  - As duas tabelas novas do cache (`comissoes_vendas` e `comissoes_percentuais`) só chegam ao site depois que o painel do
    PC roda o código novo. Para isso, feche e abra o `iniciar.bat`: a primeira extração lê a comissão (e os brindes, se
    ainda faltarem) e manda ao site. A leitura da comissão leva uns 8 segundos a mais em cada extração.
  - Até lá, a aba avisa que a comissão ainda não chegou.
  - O código anterior do site aceita o cache com as tabelas novas.
- **As regras:** a seção nova `comissao` (os motivos dos brindes) entra com o padrão nas versões já salvas. O código
  anterior ignora essa seção.

#### Premiações – supervisores pelos regulamentos de nov/2026 (sem migração)

A aba **Supervisores** deixa a conta do Power BI (cinco indicadores × R$ 5.000) e passa a seguir os regulamentos: Marcos
(BA) e Ronaldo (ES) com variável de R$ 6.000, Valdirene (ES) com R$ 9.000 e o prêmio da inadimplência (veja o README,
"Como a premiação é calculada"). Vale para todos os meses.

- **Ordem:** qualquer uma; não há migração e os dados que o PC manda não mudaram (a conta usa tabelas que o cache já
  traz: vendas, devoluções, brindes, `clientes_detalhes.data_cadastro` e títulos).
- **As regras salvas** (`regras`, nome `premiacoes`) da versão 1 são convertidas ao abrir: ficam os nomes, a meta do mix,
  os produtos fora do mix, os dias da inadimplência e as metas trocadas em cada mês (as do ES valem para o Ronaldo e a
  Valdirene); o resto vem do padrão. Nada é gravado até alguém salvar no Configurar. Antes de publicar, leia a última
  versão salva (SELECT só de leitura) e ensaie a conversão com ela.
- **Depois de publicar:** confira em Configurar › Supervisores o variável da Valdirene (R$ 9.000 é "para fins de exemplo"
  no regulamento) e as metas de todo mês de clientes novos (40) e de reativação (20). As abas Vendedores e Comissão não
  mudam. Peça a quem estava com a página aberta para recarregá-la.
- **Voltar atrás:** o código anterior abre uma versão salva no formato novo com os padrões dele (as chaves novas não têm
  os nomes das antigas), mas perde as metas trocadas em cada mês. Para recuperá-las, grave de novo a última versão 1
  (está na tabela `regras`, com o id de antes).

#### Subtarefa automática na agenda (migração 035)

Quem entra numa tarefa com autonomia (que passa a vir marcada) ganha a subtarefa automática "Crie as suas subtarefas
para programar a execução desta tarefa", no dia em que entrou e no seguinte, pulando sábado e domingo (veja o README,
"Subtarefa automática"). Com autonomia, o participante também passa a escolher o dia das subtarefas que cria para si.

- **Ordem:** qualquer uma: os dados que o PC manda não mudaram.
- **A migração 035** acrescenta `automatica` (falso nas que existem) e `inicio` (vazio) em `agenda_subtarefas`, com um
  CHECK (`inicio` até o `prazo`) e um índice único (uma automática por pessoa em cada tarefa). Nada existente muda:
  as tarefas de antes não ganham automáticas. Ensaie em BEGIN/ROLLBACK, como as outras.
- **Depois de publicar:** crie uma tarefa com prazo para depois de amanhã e uma pessoa de teste; a automática aparece
  para ela hoje e no próximo dia de segunda a sexta. Tire a autonomia e salve: a automática sai.
- **Voltar atrás:** o código anterior não conhece as colunas novas e mostraria as automáticas como subtarefas comuns,
  só no dia do prazo. Antes de voltar, apague-as (`DELETE FROM agenda_subtarefas WHERE automatica`); as colunas podem
  ficar.

#### Kanban das tarefas pelo vencimento (sem migração)

O kanban da agenda deixa as colunas A fazer, Fazendo e Concluída e passa a mostrar as tarefas abertas pelo vencimento
do prazo (Vencido, Vence hoje, Vence essa semana e Vence depois), com as concluídas numa coluna à parte (veja o
README, "Kanban das tarefas"). O card não se arrasta mais; a situação se muda na janela da tarefa.

- **Ordem:** qualquer uma; não há migração e os dados que o PC manda não mudaram.
- **Voltar atrás:** é só voltar o código; nada foi gravado de um jeito novo.

#### Excluir notificações do sino (migração 036)

Cada notificação do sino ganha uma lixeira, e o topo do painel ganha **Excluir todas** (veja o README, "Notificações
(o sino)").

- **Ordem:** qualquer uma: os dados que o PC manda não mudaram.
- **A migração 036** só acrescenta `excluida_em` (vazio) em `notificacoes`; nada existente muda. A excluída fica na
  tabela, escondida, até a limpeza dos 90 dias: assim o aviso de prazo, que sai uma vez só, não volta. Ensaie em
  BEGIN/ROLLBACK, como as outras.
- **Depois de publicar:** abra o sino, exclua uma notificação e recarregue a página: ela não volta, e o número cai se
  ela não tinha sido lida.
- **Voltar atrás:** o código anterior não conhece a coluna e mostraria de novo as que foram excluídas. Se isso
  incomodar, antes de voltar apague-as de vez (`DELETE FROM notificacoes WHERE excluida_em IS NOT NULL`); a coluna
  pode ficar.

#### API pública da Gestão (migração 039)

Outro aplicativo passa a ler a página Gestão pela API pública, `https://bi.maisvida.cloud/api/v1`, só para ler (veja
[api_publica.md](api_publica.md) e o README, "Outros aplicativos (API pública)"). O menu com o nome ganha **Aplicativos
conectados**. Na mesma versão, o catálogo da Gestão (`/api/gestao/catalogo`, usado só nos formulários) passa a ser só
do administrador.

- **Ordem:** qualquer uma: os dados que o PC manda não mudaram.
- **A migração 039** só cria a tabela `chaves_api`; nada existente muda. Ensaie em BEGIN/ROLLBACK, como as outras.
- **Caddy:** nada muda. O endereço `/api/v1` passa pelo mesmo `reverse_proxy`, com o cabeçalho `Authorization`.
- **Config:** a seção `[api]` é opcional (padrões no código: ligada, chave de 90 dias). Para desligar a API sem
  publicar código, ponha `ativa = nao` em `[api]` no `config.ini` do servidor e rode `docker compose restart`.
- **Depois de publicar:** de fora, `curl -i https://bi.maisvida.cloud/api/v1/eu` responde 401 em JSON. Com um usuário
  de teste, `POST /api/v1/entrar` devolve a chave, e `GET /api/v1/eu` com ela devolve 200. Depois, desconecte o
  aplicativo de teste em Aplicativos conectados.
- **Voltar atrás:** o código anterior não lê a tabela (ela fica guardada) e as rotas `/api/v1` somem. Para apagar as
  chaves de vez: `DROP TABLE chaves_api` e `DELETE FROM migracoes WHERE versao = '039_chaves_api'`.

#### Vendedores do acesso em Usuários (migração 040)

Os vendedores que cada visualizador vê saem da configuração das páginas e vão para a tela **Usuários**: todos, só as
equipes marcadas ou só alguns, valendo para todas as páginas (Metas, Projeções, Sugestão, Premiações, Devoluções,
Assistente, Gestão, API pública e, agora também, Reavaliação de Crédito). As abas de Metas continuam em Metas ›
Configurar.

- **A migração 040** cria `usuarios.escopo` a partir do acesso de Metas (com lista de vendedores: só eles; sem lista:
  as equipes das abas; sem abas: o "todos" ou as listas de "só alguns" das páginas com escolha própria que a pessoa
  tem) e apaga `vendedores`, `escopo_projecoes`, `escopo_assistente` e `escopo_gestao`. Quem fica sem vendedores sai
  num aviso do log da migração e na tela Usuários.
- **Antes de publicar:** compare, para cada visualizador do site, o que ele vê hoje em cada página com o que passa a
  ver (a 040 no banco de prévia). Quem tinha uma escolha própria diferente da de Metas numa página pode passar a ver
  menos nela; quem tem a página Crédito passa a ver só os clientes dos vendedores dele.
- **Voltar atrás:** as colunas antigas foram apagadas: restaure o dump de antes, não só a pasta.
- **PC:** recebe a 040 quando o código for atualizado lá (os acessos do PC são outros).

#### Premiações por pessoa, PDF das premiações e bloqueio no crédito (migração 041)

Três mudanças juntas (veja o README, "Página Premiações" e "Página Reavaliação de Crédito"):
- **Premiações › Configurar › Acesso por usuário:** as abas e os quadros de supervisor de cada visualizador (coluna
  `usuarios.premiacoes`). O botão **Baixar PDF** da página monta a tabela da aba aberta no servidor (fpdf2, que a
  imagem já tem).
- **Reavaliação de Crédito:** o bloqueio do cliente no cadastro do ERP (tabela nova e opcional do cache,
  `clientes_bloqueio`), que só aparece: o parecer não muda.

- **Ordem:** qualquer uma. O site com o código anterior aceita o pacote novo do PC (a tabela nova fica fora das que ele
  confere), e o site novo aceita o pacote do PC com o código anterior: o crédito avisa que o bloqueio ainda não chegou.
  O bloqueio só aparece no site depois que o **PC** rodar o código novo (reabrir o iniciar.bat) e mandar uma extração.
- **A migração 041** acrescenta `usuarios.premiacoes` (com um CHECK do formato) e preenche quem já tem a página
  Premiações com as três abas e os três supervisores, o mesmo de antes (o acesso de vendedores continua limitando a aba
  Supervisores). Quem ganhar a página depois começa sem nenhuma aba. Ensaie em BEGIN/ROLLBACK e confira, para cada
  visualizador do site, o que ele vê antes e depois: deve ser igual.
- **Depois de publicar:** em Premiações › Configurar › Acesso por usuário, escolha as abas e os quadros de cada pessoa
  (por exemplo, o supervisor do ES só com o quadro do Ronaldo). Baixe o PDF de cada aba como administrador e como uma
  pessoa de acesso limitado. No crédito, depois do envio do PC, abra um cliente bloqueado no ERP.
- **Voltar atrás:** o código anterior não lê a coluna (ela pode ficar) e ignora a tabela do cache. Quem tinha a página
  volta a ver tudo o que os vendedores do acesso permitem. Para apagar de vez: `ALTER TABLE usuarios DROP COLUMN
  premiacoes` e `DELETE FROM migracoes WHERE versao = '041_premiacoes_acesso'`.
- **PC:** recebe a 041 quando o código for atualizado lá; a extração passa a ler também o bloqueio dos clientes (uma
  consulta a mais no cadastro de clientes).

#### Faixa da sugestão de metas (sem migração)

A Sugestão de Metas ganha a **faixa** (piso e teto) na meta de volume de cada linha, as colunas **Variação** e **Faixa** na
tabela e os campos da faixa em Configurar › Regras da conta (veja o README, "Como a sugestão é calculada").

- **Ordem:** qualquer uma; não há migração e os dados que o PC manda não mudaram.
- **Regras:** as regras `sugestao` gravadas não têm os campos novos; o código preenche com o padrão ao ler (faixa ligada,
  teto 20%, folga do piso 0%), e o próximo Salvar em Configurar grava uma versão com eles. A sugestão muda assim que o
  código subir, sem ninguém abrir Configurar (a de nov/26 cai de R$ 4.905 mil para R$ 4.864 mil nos dois estados); o
  que já foi aprovado não é regravado, e os ajustes de volume gravados continuam valendo.
- **Depois de publicar:** abra a Sugestão de Metas e confira a coluna Faixa (↑ piso, ↓ teto, —) e, em Configurar › Regras
  da conta, os três campos da faixa.
- **Voltar atrás:** é só voltar o código; a versão anterior ignora os campos novos das regras.

#### Manejo da Base (migração 044)

Página nova, só no site (veja o README, "Página Manejo da Base"): as listas de clientes para passar para a central ou
inativar, a justificativa de quem pode justificar e o veredito do administrador.

- **Ordem:** qualquer uma; os dados que o PC manda não mudaram (a página usa tabelas que o cache já tem).
- **A migração 044** só cria: as tabelas `manejo_rodadas`, `manejo_sugestoes` e `manejo_eventos`, a coluna
  `usuarios.manejo` e o nome `manejo` na tabela `regras`. Não mexe em dado nenhum. Ensaie em BEGIN/ROLLBACK.
- **A campanha começa desligada:** publicar não cria lista nenhuma. Depois de publicar, em Usuários, libere a página
  Manejo da Base para cada pessoa; em Manejo da Base › Configurar, marque quem pode justificar, confira os vendedores
  da central e ligue a campanha. A lista do mês nasce nesse momento, com o prazo no penúltimo dia útil.
- **A cada envio do PC**, o site atualiza a lista à parte (`Aplicacao.depois_de_receber`): se o banco estiver fora do
  ar, o recebimento dos dados segue normal e a lista é atualizada na próxima leitura da página.
- **Voltar atrás:** o código anterior ignora as tabelas, a coluna e as regras novas (podem ficar). Para apagar de vez:
  `DROP TABLE manejo_eventos, manejo_sugestoes, manejo_rodadas`, `ALTER TABLE usuarios DROP COLUMN manejo`,
  `DELETE FROM regras WHERE nome = 'manejo'`, voltar o `regras_nome_check` sem `'manejo'` e
  `DELETE FROM migracoes WHERE versao = '044_manejo'`. As justificativas e os vereditos vão junto: tire um dump antes.
- **PC:** recebe a 044 quando o código for atualizado lá; a página só avisa que as listas ficam no site.

#### CRM (migração 045)

Página nova, no PC e no site (veja o README, "Página CRM"): a nota de 0 a 100 de cada cliente, com a aderência à
frequência, a pontualidade de pagamento, o mix ideal do segmento e a rentabilidade.

- **Ordem:** qualquer uma; os dados que o PC manda não mudaram (a página só lê tabelas que o cache já tem: pedidos de
  venda, pedidos um a um, rede, títulos a receber e vendas por cliente e produto).
- **A migração 045** só acrescenta o nome `crm` ao `regras_nome_check`. Não cria tabela (o usuário só de leitura
  `bi_leitura` não precisa de GRANT novo) nem mexe em dado nenhum. Ensaie em BEGIN/ROLLBACK.
- **Sem regras gravadas, vale o padrão do código** (`bi/crm.py`, `PADRAO`): as faixas combinadas, o mix da planilha MIX
  IDEAL SEGMENTOS com os ajustes e os custos de jan a set de 2026 da planilha "Custos Industriais". O primeiro Salvar em
  CRM › Configurar grava a versão 1 na tabela `regras`.
- **Depois de publicar:** em Usuários, libere a página CRM para quem vai usá-la (os vendedores que cada pessoa vê valem
  aqui também). Abra a página como administrador e confira os cartões, um cliente de cada frequência e o Excel; abra
  como uma pessoa de acesso limitado e confira que só aparecem os clientes dos vendedores dela. A primeira leitura depois
  de cada envio do PC refaz a conta do cache inteiro (alguns segundos); as outras usam a conta guardada.
- **Todo mês:** quando sair o custo industrial do mês, digite ou importe em CRM › Configurar › Custos e salve. Os
  quintis da rentabilidade passam a contar até esse mês.
- **Voltar atrás:** o código anterior ignora as regras do CRM (podem ficar). Para apagar de vez:
  `DELETE FROM regras WHERE nome = 'crm'`, voltar o `regras_nome_check` sem `'crm'` e
  `DELETE FROM migracoes WHERE versao = '045_crm'`. Os custos e o mix editados vão junto: tire um dump antes.
- **PC:** recebe a 045 quando o código for atualizado lá; o CRM do PC tem as regras dele (o banco do PC é outro).

#### Capa de análise de crédito (migrações 046 e 049)

Página filha do Crédito (veja o README, "Capa de análise de crédito"): a capa de um cadastro novo ou de uma reanálise,
com a indicação de prazo e limite, o concedido e a justificativa. As capas registradas podem ser buscadas e editadas.

- **Ordem:** o site primeiro, depois o PC. A capa funciona com o cache de hoje; só a ligação da capa de cadastro novo
  ao cliente, pelo CNPJ, espera o PC mandar a tabela `clientes_cnpj` (o iniciar.bat com o código novo).
- **A migração 046** deixa `credito_serasa.id_cliente` vazio para o PDF do cadastro novo, com o índice único
  `credito_serasa_mesmo_arquivo_sem_cliente`, e cria `credito_capas`. **A 049** acrescenta a edição em versões:
  `versao_anterior`, `substituida_em` e `editada_em/por/por_nome`. Nenhuma das duas mexe em dado que já existe. Ensaie
  em BEGIN/ROLLBACK.
- **Depois de publicar:** abra Crédito › Capa de análise de crédito. Faça uma capa de cadastro novo com um PDF do Serasa
  e uma de reanálise, busque pelo cliente e pelo CNPJ e edite uma delas. A página do cliente mostra as capas junto das
  reanálises.
- **Voltar só a 049:** o código anterior mostraria também as versões substituídas. Tire um dump e rode
  `UPDATE credito_capas SET versao_anterior = NULL`, `DELETE FROM credito_capas WHERE substituida_em IS NOT NULL`,
  `ALTER TABLE credito_capas DROP COLUMN versao_anterior, DROP COLUMN substituida_em, DROP COLUMN editada_em,
  DROP COLUMN editada_por, DROP COLUMN editada_por_nome` e
  `DELETE FROM migracoes WHERE versao = '049_credito_capas_edicao'`.
- **Voltar a 046 também:** o código anterior ignora as capas. Para apagar de vez, depois do dump: `DROP TABLE
  credito_capas`, `DELETE FROM credito_serasa WHERE id_cliente IS NULL`, `DROP INDEX
  credito_serasa_mesmo_arquivo_sem_cliente`, `ALTER TABLE credito_serasa ALTER COLUMN id_cliente SET NOT NULL` e
  `DELETE FROM migracoes WHERE versao = '046_credito_capas'`.
- **PC:** recebe a 046 e a 049 quando o código for atualizado lá; as capas ficam só no site (no PC, a página avisa).

#### Limites do Assistente por pessoa (migração 047)

Os limites do Assistente saem do `config.ini` para Configurações do assistente › Limites (veja o README, "Chave, custo
e limites"): gasto total por dia e por mês e, por pessoa, perguntas por dia e gasto por dia e por mês, com um padrão e
limites próprios.

- **Ordem:** qualquer uma; nada muda no que o PC manda.
- **A migração 047** só acrescenta o nome `assistente` ao `regras_nome_check`. Não cria tabela nem mexe em dado
  nenhum. Ensaie em BEGIN/ROLLBACK.
- **Sem limites gravados, nada muda:** valem `limite_diario` e `limite_custo_dia` de `[ia]` no `config.ini` do site,
  como antes. O primeiro Salvar na tela grava a versão 1 na tabela `regras` e, dali em diante, o `config.ini` não
  conta mais para os limites.
- **Depois de publicar:** abra Assistente › Configurações › Limites, confira as pessoas da tabela (quem tem o
  Assistente no acesso) e o uso de hoje e do mês, e salve os limites.
- **Voltar atrás:** o código anterior ignora os limites gravados (podem ficar) e volta a usar os do `config.ini`.
  Para apagar de vez: `DELETE FROM regras WHERE nome = 'assistente'`, voltar o `regras_nome_check` sem `'assistente'`
  e `DELETE FROM migracoes WHERE versao = '047_limites_assistente'`.
- **PC:** recebe a 047 quando o código for atualizado lá; os limites do PC são outros (o banco do PC é outro).

#### Atividade com outras pessoas (migração 048)

A atividade da agenda passa a ter "Quem faz", como as pessoas da tarefa (veja o README, "Atividade com outras
pessoas"): quem cria escolhe as pessoas, com ou sem autonomia, e cada uma marca o próprio dia.

- **Ordem:** qualquer uma; nada muda no que o PC manda.
- **A migração 048:**
  - cria `agenda_atividade_pessoas` (quem faz cada atividade, a autonomia e `desde`, o dia em que entrou) e põe nela o
    dono de cada atividade que já existe;
  - acrescenta `usuario` (de quem é o dia) e `concluida_por` em `agenda_registros`, preenchidos com o dono, e troca a
    regra de um registro por atividade e dia (`agenda_registros_dia_unico`) por um por atividade, pessoa e dia;
  - acrescenta `atividade` e `dia` em `notificacoes` (o aviso de uma atividade e o dia em que a agenda abre).
- **Ensaio:** no banco do site, em BEGIN/ROLLBACK, confira depois da migração que o número de linhas de
  `agenda_atividade_pessoas` é o de `agenda_atividades` e que nenhum registro ficou sem `usuario`.
- **Nada muda nas atividades de antes:** cada uma continua só do dono, com o histórico dele.
- **Depois de publicar:** crie uma atividade para outra pessoa e confira o aviso no sino dela e o dia na agenda das
  duas; o histórico mostra cada pessoa.
- **Voltar atrás exige o dump:** o código anterior conclui com `ON CONFLICT (atividade, dia)`, regra que não existe
  mais, e daria erro ao concluir. À mão: apagar os registros de quem não é o dono, recriar a regra
  `UNIQUE (atividade, dia)`, `DROP COLUMN usuario, concluida_por` em `agenda_registros`,
  `DROP TABLE agenda_atividade_pessoas`, `DROP COLUMN atividade, dia` em `notificacoes` e
  `DELETE FROM migracoes WHERE versao = '048_agenda_atividade_pessoas'`.
- **PC:** recebe a 048 quando o código for atualizado lá (o iniciar.bat aplica); a agenda do PC é outra.

#### Contrato de avalista (migração 050)

Página filha do Crédito (veja o README, "Contrato de avalista"): o contrato de quando o cliente compra num CNPJ que
não está no nome dele, preenchido na tela, guardado e baixado em PDF igual ao modelo em Word.

- **Ordem:** só o site precisa; nada muda no que o PC manda. A busca "Já é cliente?" usa o que o cache já tem (a razão
  social e, quando o PC manda a tabela `clientes_cnpj`, o CNPJ).
- **A migração 050** cria `credito_avalistas` e acrescenta `avalista` aos nomes aceitos em `regras` (os dados da Mais
  Vida que saem no contrato). Não mexe em dado que já existe. Ensaie em BEGIN/ROLLBACK.
- **Sem pacote novo:** o PDF usa o fpdf2, que a imagem já tem. A letra vai junto com o código, em `bi/fontes/` (três
  arquivos `.ttf`): confira que chegaram ao servidor, porque sem eles o PDF não sai.
- **Depois de publicar:** abra Crédito › Avalista. Como administrador, complete em "Alterar" os dados da Mais Vida
  que o modelo Pessoa física pede (inscrição estadual e, de quem representa, nacionalidade, estado civil, profissão
  e CPF; o RG saiu do contrato em 2026-11-26, sem migração). Faça um contrato de cada tipo, baixe o PDF e compare com
  o modelo em Word.
- **Voltar atrás:** o código anterior ignora a tabela. Para apagar de vez, depois do dump: `DROP TABLE
  credito_avalistas`, `DELETE FROM regras WHERE nome = 'avalista'`, recriar `regras_nome_check` sem `'avalista'` e
  `DELETE FROM migracoes WHERE versao = '050_credito_avalistas'`.
- **PC:** recebe a 050 quando o código for atualizado lá; os contratos ficam só no site (no PC, a página avisa).

#### Gravação do limite e do prazo no ERP (migração 054)

Quem o administrador marcar em Reavaliação de Crédito › Configurar manda gravar no ERP, pelo botão da página do cliente,
o limite e o prazo da decisão mais recente (veja o README, "Gravar no ERP").

- **Migração 054:** cria a tabela `credito_gravacoes` (os pedidos de gravação). Não muda nenhuma tabela que já existe.
- **Ordem:** qualquer uma. O site novo com o coletor antigo mostra a situação e avisa que o coletor ainda não grava; o
  coletor novo com o site antigo só manda duas tabelas a mais no cache (`clientes_prazo` e `prazos_erp`), que o site
  antigo aceita. O botão só funciona com os dois atualizados, a gravação ligada no coletor e uma leitura do ERP feita
  pelo coletor novo (é ela que traz o número dos prazos).
- **Coletor:** pacote novo (`montar_pacote.ps1`, sem semente; ele leva dois arquivos a mais, `bi/fb_gravacao.py` e
  `bi/ordem_gravacao.py`), `docker compose build` e `docker compose up -d`, fora de uma leitura. A leitura passa de 32
  para 34 consultas (as duas novas são pequenas).
- **Ligar:** `[gravacao] ligada = sim` no `config.ini` do coletor e as pessoas marcadas em Configurar; veja
  [Gravação do limite e do prazo no ERP](#gravação-do-limite-e-do-prazo-no-erp).
- **Para voltar:** `ligada = nao` no coletor desliga a gravação sem mexer no resto.

#### Liberação temporária de limite e prazo (migração 055)

Quem pode gravar no ERP libera um limite ou um prazo só para uma venda, e o painel devolve o valor de antes dois dias
úteis depois (veja o README, "Liberação temporária").

- **Migração 055:** cria a tabela `credito_liberacoes` e passa a aceitar, em `credito_gravacoes`, as origens
  `liberacao` e `volta` (troca a regra `credito_gravacoes_origem_check`). Nenhuma linha que já existe muda.
- **Ordem:** só o site. O coletor não muda: a ida e a volta são as mesmas ordens de limite e prazo que ele já atende.
- **Depois de publicar:** nada a configurar. Quem já está marcado em "Quem pode gravar no ERP" vê os três botões de
  **liberar temporariamente** (apenas limite, apenas prazo, limite e prazo) no formulário de registro da reanálise,
  junto de "Registrar reanálise e gravar no ERP". As voltas saem no sinal do coletor (a cada 20 segundos); com o site
  reiniciado, a primeira sai em até 20 segundos depois de o coletor dar sinal de novo.
- **Para voltar atrás:** antes de voltar ao código anterior, confira que não há liberação em aberto (`SELECT id,
  id_cliente, situacao, volta_em FROM credito_liberacoes WHERE situacao IN ('gravando', 'em_vigor', 'voltando',
  'problema')`): o código anterior não faz a volta, e o cadastro ficaria com o valor temporário até alguém mudar no
  ERP. O código anterior ignora a tabela nova.

#### Inadimplência (sem migração)

Página nova, no PC e no site (veja o README, "Página Inadimplência"): as parcelas vencidas há mais de 7 dias, parcela a
parcela, com a visão geral, a lista de cobrança, os vendedores e o comportamento de pagamento.

- **Ordem:** qualquer uma; não há migração nem tela de configuração.
  - As duas tabelas novas do cache (`parcelas_receber` e `titulos_detalhes`) só chegam ao site depois que o painel do PC
    roda o código novo. Para isso, feche e abra o `iniciar.bat`: ele vê que as tabelas faltam, extrai de novo sozinho em
    até 1 minuto (sem precisar de cópia nova do ERP) e manda ao site. A leitura das parcelas leva uns 20 segundos a mais
    em cada extração, e o arquivo do cache cresce cerca de 9 MB.
  - Até lá, a página abre contando por título (o vencimento da última parcela e o que falta do título), com o aviso no
    topo; o prazo combinado, a nota, os juros e os abatimentos ficam de fora.
  - O código anterior do site aceita o cache com as tabelas novas.
- **Depois de publicar:** em Usuários, libere a página Inadimplência para quem vai usá-la (os vendedores que cada pessoa
  vê valem aqui também; os administradores já veem). Abra como administrador e confira, na Visão geral, que a soma das
  faixas de atraso é o valor do cartão e que a vencer + vencido + inadimplente é o total em aberto; na aba Vendedores,
  que o Total é o mesmo valor. Abra como uma pessoa de acesso limitado e confira que só aparecem as carteiras dos
  vendedores dela e que o Excel e o PDF saem com as linhas da tela.
- **Para conferir com o ERP** depois que as parcelas chegarem (com a cópia de 02/12/2026: R$ 346.352,87 em 259 parcelas de
  167 clientes): no banco do ERP, a soma de `VALORRECEBER − VALORRECEBIDO` das parcelas com `QUITADO = 0` e vencimento
  há mais de 7 dias do dia da cópia, dos títulos de venda a cliente não cancelados.
- **O número não é o do cartão do Crédito nem o do Manejo:** lá o título conta inteiro, pelo vencimento da última
  parcela (o README tem a tabela com os três).
- **Voltar atrás:** basta o código anterior; nada foi gravado no banco. As tabelas novas do cache podem ficar (o código
  anterior não as lê).
- **PC:** a página funciona lá também, depois de reabrir o `iniciar.bat`.

#### Sincronização (migração 053)

Página nova: quando os dados do ERP chegaram ao site, o que o coletor está fazendo (com barra de andamento) e o botão
**Sincronizar agora**, só para administradores. O histórico fica na tabela `sincronizacoes`, só no site. O rodapé de
todas as páginas passa a dizer `Fonte: ERP lido em ...` quando os dados vêm do coletor.

- **São duas publicações, nesta ordem:** primeiro o site (o roteiro de sempre, com a 053), depois o coletor (veja
  [Atualizar o código do coletor](#atualizar-o-código-do-coletor)). Entre uma e outra tudo continua funcionando: o
  site novo com o coletor antigo mostra **Coletor sem sinal** (o antigo não manda sinal) e registra as chegadas dos
  dados no histórico; o coletor novo com o site antigo só anota uma vez `o site não respondeu ao sinal`.
- **Depois de publicar os dois:** abra a página como administrador. Em até 20 segundos ela mostra o coletor ligado e a
  próxima leitura. As leituras de antes da versão não aparecem no histórico.
- **Para os outros:** marque a página em Usuários; quem não é administrador vê tudo, sem o botão.
- **O número de minutos entre pedidos** é `intervalo_pedido_min` em `[coletor]` do `config.ini` do coletor (15; 0
  desliga a regra). Não é preciso pôr a linha: sem ela vale 15.
- **A agenda respeita o mesmo intervalo:** o horário marcado que chega menos de 15 minutos depois do fim de uma
  leitura (ou no meio dela) é dado como atendido por ela. Um pedido às 11:50 vale pelo horário das 12:00; o log do
  coletor diz `horário das 12:00 atendido pela leitura que terminou às 11:56`, e a página não mostra atraso.
- **O coletor passa a conferir a agenda a cada 20 segundos** (era a cada minuto), e a leitura encerrada por passar do
  tempo máximo agora espera 10 minutos antes de tentar de novo (antes tentava na volta seguinte).

#### Voltar as regras para uma versão anterior

Cada Salvar em Metas › Configurar, em Projeções › Configurar, em Sugestão de Metas › Configurar e em Premiações ›
Configurar grava uma versão nova na
tabela `regras`. Para voltar a
uma delas, no console SQL (`docker exec -it bi_banco psql -U bi -d bi`):

```sql
-- as versões, da mais nova para a mais antiga (nome = metas, projecoes, sugestao, premiacoes, credito, manejo ou crm)
SELECT id, nome, salva_em, salva_por_nome FROM regras ORDER BY id DESC LIMIT 20;
-- copia a versão 12 como a mais nova (troque o 12)
INSERT INTO regras (nome, dados, salva_por_nome) SELECT nome, dados, 'volta para a versão 12' FROM regras WHERE id = 12;
```

Depois, `docker compose restart bi`: o painel lê as regras do banco quando sobe. No PC, use o `psql` do PostgreSQL
instalado (veja [Banco de dados no PC](#banco-de-dados-no-pc-postgresql)) e feche e abra o painel.

#### Comandos úteis

```bash
cd /opt/bi-mais-vida/deploy
docker compose logs banco --tail 50              # mensagens do banco
docker exec -it bi_banco psql -U bi -d bi        # console SQL (\dt lista as tabelas, \q sai)
docker stats bi_banco                            # memória em uso
```

Não troque a imagem para outra versão principal do Postgres (por exemplo, 19) só mudando o número: o formato dos
arquivos muda entre versões principais. Para trocar, faça a cópia, suba o banco novo vazio e restaure nele.

### Esqueci a senha de administrador do site

O banco só é visto de dentro do Docker, então o comando roda no container do painel, com ele no ar:

```bash
cd /opt/bi-mais-vida/deploy
docker compose exec bi python app.py --senha LOGIN   # pede a senha nova duas vezes
```

Se o login não existir, ele cria um administrador com esse nome. A senha vale na hora, sem reiniciar.

### Banco de dados no PC (PostgreSQL)

O painel do PC também guarda usuários, regras, conversas e uso do Assistente num PostgreSQL, instalado no próprio
Windows. Sem ele, ninguém entra no painel do PC, mas a extração e o envio dos dados ao site continuam.

#### Instalar (uma vez)

1. Baixe o instalador do PostgreSQL 18 para Windows em postgresql.org/download/windows (o da EDB) e instale com as
   opções padrão: porta 5432 e serviço `postgresql-x64-18`, que abre junto com o Windows. Anote a senha do
   usuário `postgres`. O Stack Builder, no fim, não é necessário. O instalador só aceita conexões deste
   computador. Não abra a porta 5432 no firewall.
2. Crie o usuário e o banco do painel, no PowerShell (troque a senha; ele pede a senha do `postgres`):

   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE ROLE bi LOGIN PASSWORD 'UMA_SENHA_FORTE'" -c "CREATE DATABASE bi OWNER bi"
   ```

3. No `config.ini` do PC, acrescente:

   ```ini
   [postgres]
   senha = UMA_SENHA_FORTE
   ```

   O resto (`host = localhost`, porta, banco e usuário `bi`) vem de `config.exemplo.ini`.
4. Instale o pacote do banco: `pip install "psycopg[binary]==3.3.6" psycopg-pool==3.3.3`.
5. Feche e abra o painel (`iniciar.bat`). Na janela preta aparecem as migrações e a importação dos arquivos do PC
   (veja [Versão que trouxe os usuários e as regras para o banco](#versão-que-trouxe-os-usuários-e-as-regras-para-o-banco)).

#### Cópia de segurança no PC

O `deploy/backup_banco_pc.ps1` grava uma cópia (`pg_dump`) por dia em `Documentos\backups-bi-banco` e apaga as de
mais de 14 dias. Para instalar:

1. Crie o arquivo `%APPDATA%\postgresql\pgpass.conf` (a pasta `postgresql` pode não existir) com uma linha:
   `localhost:5432:bi:bi:UMA_SENHA_FORTE`. É de onde o `pg_dump` lê a senha.
2. Agende, no PowerShell (os comandos estão também no começo do script):

   ```powershell
   $acao = New-ScheduledTaskAction -Execute powershell.exe -Argument '-NoProfile -ExecutionPolicy Bypass -File "C:\Users\Micro\Desktop\BI MAIS VIDA\bi-mais-vida\deploy\backup_banco_pc.ps1"'
   Register-ScheduledTask -TaskName "BI Mais Vida - copia do banco" -Action $acao -Trigger (New-ScheduledTaskTrigger -Daily -At 12:30)
   ```

3. Rode uma vez à mão para conferir: `powershell -ExecutionPolicy Bypass -File deploy\backup_banco_pc.ps1`.

Para voltar o banco do PC para uma cópia (perde o que foi gravado depois dela), feche o painel e rode:

```powershell
& "C:\Program Files\PostgreSQL\18\bin\pg_restore.exe" -U bi -h localhost -d bi --clean --if-exists "$env:USERPROFILE\Documents\backups-bi-banco\bi-AAAA-MM-DD.dump"
```

### Coletor: instalar, medir e manter

O coletor é o mesmo código do painel, sem a parte da página: a extração (`bi/cache.py`), a conexão somente leitura
(`bi/fb.py`) e o envio (`bi/publicacao.py`), chamados por `bi/coletor.py`. Roda num contêiner Docker (`bi_coletor`)
numa máquina Linux da rede do servidor do ERP. O que ele faz e por quê está no começo de
[bi/coletor.py](../bi/coletor.py).

| O quê | Onde |
|---|---|
| A máquina Linux (Ubuntu 22.04, 4 processadores, 8 GB de memória; em 15/12/2026 o disco tinha 4 GB livres, 86% cheio) | na rede do servidor do ERP; entra-se por SSH (o `docker` pede `sudo`). O endereço, a porta e o usuário estão com o TI |
| O servidor do banco (Firebird 2.1 Classic, porta 3050) | o endereço na rede e o caminho do banco estão em `[banco]` do `config.ini` do coletor |
| Pasta do coletor (o que o `.zip` leva: código, `Dockerfile`, `docker-compose.yml`, `LEIA-ME.txt`) | `/opt/bi-coletor`, na máquina Linux |
| `config.ini` do coletor: endereço do banco, usuário de leitura, chave de envio e horários. **Tem senhas** | `/opt/bi-coletor/config.ini`, dono `10001`, modo `600`; nunca no git |
| O que ele guarda: o último cache (com o histórico da carteira), o estado e a trava | `/opt/bi-coletor/dados/` |
| Registro de cada leitura e envio (5 arquivos de 5 MB) e os relatórios das medições | `/opt/bi-coletor/logs/` |
| Contêiner `bi_coletor` (Python 3.11, usuário 10001, sem privilégios, sistema de arquivos só para leitura, até 1,5 GB e 1 processador, horário de Brasília, nenhuma porta publicada) | `/opt/bi-coletor/docker-compose.yml` |

Ele não divide rede, volume nem nome com os outros contêineres da máquina.

**Este repositório é público.** Endereços, portas, usuários e senhas dos servidores da empresa não entram aqui nem em
nenhum arquivo do git: ficam no `config.ini` do coletor e com o TI.

**Cuidados nessa máquina.** Ela não tem só o cliente do Força de Vendas: tem o sistema inteiro em produção (API, banco
PostgreSQL, fila), em outros projetos do Docker Compose. E o disco é lento e está cheio:

- **Nada pesado em horário comercial.** Em 15/12/2026, um simples `docker system df` (que só lê) levou a espera de
  disco de 5% para 40% por alguns minutos. Montar a imagem do coletor do zero grava algumas centenas de MB: faça fora
  do horário de uso do Força de Vendas. Na montagem de 15/12/2026 (às 17h25, por decisão do usuário, com um vigia que
  abortaria sozinho) foram 2 min 19 s: a espera de disco ficou entre 20% e 46% no primeiro minuto e meio e passou de
  50% por uns 25 segundos (pico de 69%), e os contêineres do Força de Vendas seguiram saudáveis, sem reinício.
  Atualizar só o código é leve (muda uma camada pequena).
- **Não use `docker system df`, `docker system prune` nem `docker builder prune`** ali: os dois últimos apagam também o
  que é do Força de Vendas.
- **Confira o disco antes e depois** (`df -h /`): com menos de 3 GB livres, não monte a imagem.
- **Só mexa no que é do coletor:** a pasta `/opt/bi-coletor`, o contêiner `bi_coletor` e a imagem `bi-coletor-mais-vida`.

#### Antes de instalar

1. **Do TI:** o acesso SSH à máquina Linux, o endereço (IP) do servidor do banco na rede e o caminho do banco **como o
   servidor o enxerga** (uma pasta do próprio servidor, como `C:\pasta\BANCO.GDB`; não é o da pasta compartilhada da
   rede). Esses valores vão para o `config.ini` do coletor, e não para este guia.
2. **Diagnóstico da máquina** (só lê, não muda nada). Copie `deploy/coletor/diagnostico.sh` para ela e rode
   `sh diagnostico.sh IP_DO_SERVIDOR_DO_BANCO`. Ele mostra a memória e o disco livres, o Docker, os outros contêineres,
   se a porta 3050 do banco responde e se há saída para o site. O coletor precisa de 1,5 GB de memória livre durante a
   leitura e de 1 GB de disco.
3. **O usuário do banco.** Hoje é o `SYSDBA` (decisão de 15/12/2026). O mais seguro é um usuário só de leitura
   (abaixo), que pode ser criado e trocado a qualquer momento.

#### Usuário de leitura no Firebird

Com o `SYSDBA` o coletor funciona, e o teste de conexão avisa: a permissão deixa de proteger, e ficam a conexão em modo
somente leitura e o programa, que só manda `SELECT`. O risco que sobra é o da senha: ela fica no `config.ini` da máquina
Linux, e quem a pegar pode tudo no banco. Com um usuário só de leitura, quem pegar a senha só consegue ler 25 tabelas.

Para criar esse usuário, quem tem a senha do `SYSDBA` roda, no servidor do banco, na pasta `bin` do Firebird, de
preferência fora do horário comercial (o Firebird 2.1 não tem `CREATE USER` em SQL: é pelo `gsec` mesmo):

```
gsec -user SYSDBA -password SENHA_DO_SYSDBA -add BI_LEITURA -pw SENHA_NOVA
isql -user SYSDBA -password SENHA_DO_SYSDBA "localhost:CAMINHO_DO_BANCO.GDB" -i permissoes_bi_leitura.sql
```

- O arquivo `permissoes_bi_leitura.sql` sai do próprio programa, para nunca ficar atrás do código: no PC, na pasta do
  projeto, `python coletor.py --permissoes > permissoes_bi_leitura.sql`. São 23 linhas `GRANT SELECT ON ... TO
  BI_LEITURA;` e um `COMMIT;`.
- O Firebird 2.1 só considera os **8 primeiros caracteres** da senha.
- Os dois comandos foram ensaiados no Firebird 2.1.7 do PC, numa cópia do banco: rodam sem erro e não mexem em dado
  nenhum (gravam só a permissão).
- Para desfazer: o mesmo arquivo com `REVOKE SELECT ON ... FROM BI_LEITURA;` no lugar de cada `GRANT`, e
  `gsec -user SYSDBA -password SENHA_DO_SYSDBA -delete BI_LEITURA`.
- Quando uma versão nova do painel passar a ler outra tabela do ERP, o teste de conexão do coletor acusa a tabela sem
  permissão pelo nome: gere o arquivo de novo e rode o `isql` outra vez.

Depois, no `config.ini` do coletor, troque `usuario` e `senha` em `[banco]` e rode o teste de conexão. O usuário também
pode ser criado pela rede, sem abrir o prompt no servidor (o "gerenciador de serviços" do Firebird, que o `gsec` usa por
baixo; conferido no Firebird 2.1.7 do PC com `fdb.services`).

O que essa permissão garante e o que não garante: o usuário não consegue incluir, alterar nem apagar nada nas tabelas
do ERP. No Firebird 2.1, porém, qualquer usuário pode criar uma tabela nova e avançar um gerador (as sequências de
numeração); quem impede isso é o coletor, que abre a conexão em modo somente leitura e recusa qualquer comando que não
seja `SELECT` (inclusive `SELECT` com `GEN_ID`). O SQL do coletor é fixo no código: nada do que ele executa vem de fora.

**O gerador é o único ponto que o banco não segura sozinho**, com qualquer usuário: um `SELECT GEN_ID(...)` avança a
numeração mesmo numa conexão somente leitura. Nenhuma consulta do coletor usa isso, o programa recusa se usar, e os
testes (`tests/test_coletor.py`, `TestSoSelect`) falham se alguém escrever uma.

#### Instalar

1. **No PC, montar o pacote com a semente.** A semente é o `dados\cache.duckdb` do PC: ele traz o histórico da carteira
   até hoje, de onde o coletor continua (veja [O histórico da carteira no coletor](#o-histórico-da-carteira-no-coletor)).
   Abra o painel do PC uma última vez com a cópia mais nova do banco, espere a extração e rode, na pasta do projeto:

   ```powershell
   powershell -ExecutionPolicy Bypass -File deploy\coletor\montar_pacote.ps1 -ComSemente
   ```

   Sai o arquivo `dados\bi-coletor.zip` (uns 40 MB). Ele não leva `config.ini` nem senha nenhuma.
2. **Desligar o envio do PC.** No `config.ini` do PC, em `[publicacao]`, deixe `enviar_para =` vazio e feche o painel.
   A partir daqui só o coletor manda (veja [Voltar para a cópia](#voltar-para-a-cópia-a-reserva)).
3. **Levar o pacote para a máquina Linux** (`scp -P PORTA dados\bi-coletor.zip USUARIO@ENDERECO:~/`, com os dados do
   acesso que o TI passou) e abrir em `/opt`. A máquina não tem `unzip`; o Python dela abre o pacote:

   ```bash
   sudo install -d -o "$USER" -g "$USER" -m 755 /opt/bi-coletor
   python3 -m zipfile -e ~/bi-coletor.zip /opt && rm ~/bi-coletor.zip && cd /opt/bi-coletor
   ```

   (Feito em 15/12/2026, sem a semente: ela vai no dia da virada, para levar o histórico mais novo.)
4. **Preencher o `config.ini`:** `sudo cp config.modelo.ini config.ini && sudo nano config.ini`. Faltam o `host` e o
   `arquivo` do banco, o `usuario` e a `senha` do banco e a `chave` de envio (a mesma de `[publicacao]` do `config.ini`
   do site). Os comentários do arquivo explicam cada linha.
5. **Deixar o arquivo só para o coletor:**

   ```bash
   sudo chown -R 10001:10001 config.ini dados logs && sudo chmod 600 config.ini
   ```

6. **Montar a imagem, fora do horário de uso do Força de Vendas:** `sudo docker compose build`. Grava algumas centenas
   de MB no disco (veja os cuidados acima). A montagem já confere que o driver do Firebird carrega; sem ele, a imagem
   nem chega a existir. (Feito em 15/12/2026: 2 min 19 s.)
7. **Teste de conexão:** `sudo docker compose run --rm coletor python coletor.py --testar`. Ele abre o banco, pergunta
   ao próprio banco se a conexão está em modo somente leitura, faz um `SELECT` em cada uma das 25 tabelas, confere as
   permissões do usuário (com o `SYSDBA`, avisa), o histórico da carteira, a saída para o site e o relógio. Não manda
   nada. Só siga com `Tudo certo.` no fim. (Feito em 15/12/2026: 7 segundos, `Tudo certo.`, Firebird 2.1.7, conexão
   somente leitura confirmada pelo banco, as 25 tabelas lidas.)
8. **Medir** (abaixo) e acertar os horários em `[coletor]`. (Feito em 15/12/2026.)
9. **A virada.** (Feita em 15/12/2026, das 17h44 às 17h52.) Nesta ordem:
   - a semente: rode `montar_pacote.ps1 -ComSemente` no PC logo depois da última extração do painel e leve o
     `cache.duckdb` para `/opt/bi-coletor/dados`, por cima do que a medição deixou lá (`sudo chown 10001:10001`). O
     cache da medição **não** traz o histórico da carteira: ligar sem a semente manda ao site um cache sem ele;
   - `tempo_maximo_min = 30` no `config.ini` do coletor (a leitura medida levou 6 min 31 s);
   - `sudo docker compose run --rm coletor python coletor.py --testar` de novo: o item 3 tem de mostrar o histórico;
   - `sudo docker compose up -d`. Ele espera o próximo horário marcado. Para a primeira leitura sair na hora:
     `sudo docker exec bi_coletor python coletor.py --agora`;
   - `enviar_para =` vazio no `config.ini` do PC, e conferir o rodapé do site.

#### Medir a leitura no banco de produção

Antes de ligar, e sempre que a leitura parecer pesada:

```bash
sudo docker compose run --rm coletor python coletor.py --medir
```

Faz uma leitura de verdade e **não envia** (com `--enviar`, manda no fim). O relatório vai para a tela e para
`logs/medicao-AAAA-MM-DD-HHMM.txt`: o tempo e as linhas de cada consulta, a memória do coletor e os contadores de
transação do banco antes e depois. Enquanto ela roda, o TI olha o processador do servidor do banco.

O ensaio no PC, em 14/12/2026, com a cópia do banco e o Firebird 2.1.7 local:

| | No Windows | No contêiner (1 processador) |
|---|---|---|
| Tempo da leitura | 125 s (112 s de consultas) | 168 s (155 s de consultas) |
| Linhas lidas | 5,3 milhões, em 32 consultas | as mesmas |
| Memória do coletor (pico) | 979 MB | 984 MB |
| Pacote enviado | 37 MB | 37 MB |

**A medição no banco de produção**, em 15/12/2026 às 17h29 (terça-feira, ERP e Força de Vendas em uso), pelo contêiner
do servidor Linux. O relatório inteiro está em `/opt/bi-coletor/logs/medicao-2026-12-15-1735.txt` (cópia no PC, em
`logs\medicao-producao-2026-12-15-1735.txt`):

| | Produção (contêiner, 1 processador) |
|---|---|
| Tempo da leitura | 391 s, ou 6 min 31 s (332 s de consultas) |
| Linhas lidas | 5.303.547, em 32 consultas |
| Consulta mais demorada | 54 s (as vendas por cliente e item, 867 mil linhas); a segunda, 44 s (os itens dos pedidos, 975 mil) |
| Memória do coletor (pico) | 976 MB |
| Transações do ERP durante a leitura | 4.081 (umas 10 por segundo: o ERP estava em pleno uso) |
| No servidor Linux | um processador ocupado pelo coletor; espera de disco perto de 0%, com uns 10 segundos de disco ocupado no fim, ao gravar o cache (90 MB); Força de Vendas saudável, sem reinício |

O cache lido foi comparado com o do painel do PC (cópia do banco da manhã do mesmo dia): nos meses fechados, as linhas
e as somas de vendas, devoluções, pedidos, comissões e brindes são iguais. Diferem só o que muda todo dia (parcelas
pagas, cadastro de clientes) e o que entrou depois da cópia.

Na virada, às 17h46 do mesmo dia, a primeira leitura com envio levou 329 s (5 min 29 s), registrou a carteira do dia
sobre o histórico trazido do PC e mandou 37,5 MB ao site em 12 segundos.

A leitura levou 2,3 vezes o tempo do ensaio: o servidor é outro, os dados vêm pela rede e havia gente usando o ERP.
O uso do processador e do disco do servidor do ERP não aparece para o coletor: quem vê é o TI, no próprio servidor.

- **Horários.** Na virada ficaram `06:30, 12:30, 19:00`; desde 17/12/2026 são `07:00, 12:00, 15:00`, de segunda a
  sábado. Cada leitura ocupa o servidor do
  ERP por 6 a 7 minutos. O Firebird de lá é Classic (um processo por conexão): a leitura usa um processador do
  servidor, e não trava quem está gravando.
- **`isolamento`: fica `snapshot`.** O coletor vê o banco como estava no começo da leitura: as tabelas batem entre si
  (com 4 mil transações do ERP no meio da leitura, em `read_committed` uma venda poderia entrar numa tabela e faltar
  na outra). O custo do `snapshot` é o Firebird não recolher as versões antigas dos registros enquanto a leitura dura.
  Na medição isso não pesou: antes de o coletor começar, a transação ativa mais antiga do banco já estava 276 mil
  transações atrás (168.603.842, com a próxima em 168.880.235), isto é, outro sistema já mantinha uma transação
  aberta havia horas. Só troque para `read_committed` se o TI notar o banco crescendo ou ficando lento por causa da
  leitura.
- **`tempo_maximo_min`.** Uma leitura que passar disso é encerrada (o Firebird desfaz a transação quando a conexão
  cai). Deixe umas 4 vezes o tempo medido: 30 minutos (é o que está no `config.ini` de lá desde a virada).
- **Memória.** O limite do contêiner (`mem_limit: 1500m` no `docker-compose.yml`) tem folga sobre o pico medido. Cada
  tabela vai para o cache assim que é lida; antes disso, a extração inteira ficava na memória (1,9 GB).

#### Atualizar o código do coletor

Quando o painel ganhar uma tabela nova no cache, ou o próprio coletor mudar (o sinal ao site e o pedido da página
Sincronização vieram assim), ele precisa do código novo. É leve: a imagem já existe, e só a camada do código é refeita
(alguns segundos de disco). O contêiner é recriado: se houver uma leitura em andamento, espere ela terminar.

1. No PC: `powershell -ExecutionPolicy Bypass -File deploy\coletor\montar_pacote.ps1` (**sem** `-ComSemente`: o cache
   de lá já é o mais novo).
2. Na máquina Linux: `python3 -m zipfile -e ~/bi-coletor.zip /opt && cd /opt/bi-coletor && sudo docker compose up -d --build`.
   O `config.ini`, `dados/` e `logs/` não estão no pacote e ficam como estavam.
3. `sudo docker compose run --rm coletor python coletor.py --testar`. Se ele acusar uma tabela sem permissão, rode de
   novo as [permissões](#usuário-de-leitura-no-firebird).

O site aceita o cache com uma tabela a mais ou a menos, então a ordem entre atualizar o site e o coletor não importa:
a página que depende da tabela nova avisa que os dados ainda não chegaram até o coletor mandar.

#### O histórico da carteira no coletor

O histórico da carteira (quem estava ativo, e com que vendedor, em cada dia) não existe no ERP: nasce da comparação de
uma leitura com a anterior (`bi/carteira.py`). No PC ele fica no PostgreSQL. O coletor não tem PostgreSQL: lá o
histórico vive no próprio cache. Cada leitura parte das duas tabelas do cache anterior (`dados/cache.duckdb`) e grava
as novas, com a mesma regra do PC (a mesma função).

- **A semente.** A primeira leitura do coletor precisa do cache do PC na pasta `dados` (o `-ComSemente` do pacote).
  Sem ela o coletor **não** começa um histórico do zero: manda o cache sem as duas tabelas, o site mostra a cobertura
  da positivação como "aguardando" e o teste de conexão avisa.
- **Não apague `dados/cache.duckdb`.** Se a máquina se perder, o cache mais novo está no site: copie
  `/opt/bi-mais-vida/dados/cache.duckdb` do servidor do site para a pasta `dados` do coletor novo, antes da primeira
  leitura.
- **O PC deixa de registrar.** O PostgreSQL do PC fica com o histórico até o dia da virada. Se o PC voltar a enviar
  (a reserva), as mudanças dos dias em que só o coletor rodou entram no histórico do PC com a data do dia da volta.

#### Para o TI: parar e religar

Está também no `LEIA-ME.txt` da pasta do coletor.

```bash
docker stop bi_coletor      # encerra na hora, mesmo no meio de uma leitura (o Firebird desfaz a transação)
docker start bi_coletor     # religa
```

Se o banco for parado com o coletor no ar, não há problema: ele anota a falha no log e tenta de novo sozinho. Se
ninguém religar depois de um `docker stop`, o site fica com os números da última leitura.

### Trocar a chave de envio

A chave é o que garante que só o PC da empresa (ou o coletor) consegue mandar dados para o site. Ela precisa ser
**igual** em todos os lados.

1. No PC, na pasta do projeto: `python app.py --gerar-chave`. Copie a linha `chave = ...` que aparecer.
2. Troque a linha `chave = ...` em `[publicacao]` nos arquivos:
   - no PC: `config.ini`, na pasta do projeto;
   - no servidor: `/opt/bi-mais-vida/config.ini` (`nano /opt/bi-mais-vida/config.ini`);
   - no coletor, se estiver instalado: `/opt/bi-coletor/config.ini`.
3. Reinicie: no servidor, `cd /opt/bi-mais-vida/deploy && docker compose restart`. No PC, feche e abra
   o painel. O coletor lê a chave nova na leitura seguinte, sem reiniciar.

### HTTPS (Caddy)

O certificado é da Let's Encrypt, e o Caddy renova sozinho. O bloco do painel no Caddyfile é:

```
bi.maisvida.cloud {
    encode gzip
    reverse_proxy bi_metas:8050 {
        header_up X-Forwarded-For {remote_host}
    }
}
```

O Caddy repassa ao painel o IP real de quem acessa, no cabeçalho X-Forwarded-For. A linha `header_up` só deixa
isso explícito. O painel usa esse IP no limite de senhas erradas: sem ele, todo mundo apareceria com o IP do
Caddy, e 20 senhas erradas de qualquer pessoa bloqueariam o login de todos.

Cuidados ao mexer nesse arquivo:

- Ele é do app de promotoria e controla o HTTPS de todos os sistemas do servidor. Faça uma cópia antes
  (`cp -p Caddyfile Caddyfile.bak-$(date +%Y%m%d%H%M%S)`).
- O container monta esse arquivo sozinho. Editores que gravam um arquivo novo no lugar do antigo fazem o
  container continuar vendo a versão velha. Depois de editar, confira com
  `docker exec estoque_caddy cat /etc/caddy/Caddyfile`.
- Valide e só então recarregue (os outros sites não saem do ar):

  ```bash
  docker exec estoque_caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && \
  docker exec estoque_caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
  ```

- Os blocos da Evolution API, do RAG e do BI não estão no git do app de promotoria. Se alguém refizer o
  Caddyfile a partir daquele repositório, os três somem.

### Como o envio funciona por dentro

A cada 30 segundos, o painel do PC confere se o cache ou uma das planilhas mudou desde o último envio aceito.
Se mudou, ele monta um `.zip` com `cache.duckdb`, `METAS.xlsx` e `METAS PRODUTOS.xlsx` e manda para
`https://bi.maisvida.cloud/api/publicacao/receber`, assinado com HMAC-SHA256 usando a chave. A chave em si
não trafega.

O servidor confere a assinatura e a hora do envio, abre o cache e as planilhas recebidas e só então troca os
arquivos em uso. Se qualquer coisa falhar, ele mantém os dados anteriores e devolve o motivo, que aparece no
rodapé do painel do PC. O código está em [bi/publicacao.py](../bi/publicacao.py).

O coletor manda pelo mesmo caminho, com a mesma chave, só que o `.zip` leva apenas o `cache.duckdb`: um pacote sem
planilhas é aceito, e o servidor fica com as que tem. Um pacote sem o cache é recusado. O servidor não compara a data
do cache que chega com a do que está em uso: vale o último que chegar, e por isso só um dos dois (o PC ou o coletor)
envia.
