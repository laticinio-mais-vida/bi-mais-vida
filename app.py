"""BI de Metas Mais Vida — servidor local.

Uso:
    python app.py                 # abre o painel no navegador
    python app.py --sem-navegador # só sobe o servidor
    python app.py --porta 8051
    python app.py --senha LOGIN   # define a senha de um usuário (cria um administrador se não existir); no
                                  # VPS: docker compose exec bi python app.py --senha LOGIN
    python app.py --gerar-chave   # gera a chave de [publicacao], a mesma no PC e no VPS (e a de [google], outra)

O painel fica em http://127.0.0.1:<porta>. Por padrão só aceita conexões desta máquina; com
`endereco = 0.0.0.0` no config.ini, outros computadores da rede entram com login e senha.
Com `modo = vps` em [publicacao], não lê o banco do ERP: recebe os dados do computador da empresa (bi/publicacao.py)
ou do coletor, que lê o ERP de produção e não tem painel (coletor.py, `modo = coletor`).
Usuários, regras, conversas, o uso do Assistente, as campanhas da Gestão e a Agenda ficam no PostgreSQL de [postgres]
(bi/banco.py), no PC e no VPS; as reanálises de crédito, as listas do Manejo da Base e as agendas do Google, só no do
VPS.
Outro aplicativo lê a Gestão pela API pública (/api/v1, só leitura, com a chave da pessoa): docs/api_publica.md.
"""
from __future__ import annotations

import argparse
import configparser
import datetime as dt
import getpass
import hashlib
import json
import logging
import math
import mimetypes
import socket
import sys
import threading
import time
import traceback
import unicodedata
import webbrowser
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlparse

RAIZ = Path(__file__).resolve().parent
WEB = RAIZ / "web"

from bi.acesso import (COOKIE, EQUIPES, PAGINAS, SETORES, ApiOcupada, LimiteApi, LimiteTentativas,  # noqa: E402
                       Usuarios, eh_admin, escopo_vendedores, paginas_permitidas, premiacoes_permitidas,
                       quadros_comissao_permitidos, ve_equipe_comercial, visoes_permitidas)
from bi.agenda import Agenda  # noqa: E402
from bi.ajustes import AjustesVolume  # noqa: E402
from bi.aprovacao import MetasAprovadas, MetasComAprovadas  # noqa: E402
from bi.assistente import Assistente, ErroAssistente, TabelasExtras  # noqa: E402
from bi.banco import Banco, BancoForaDoAr  # noqa: E402
from bi.cache import Cache  # noqa: E402
from bi.carteira import Carteira  # noqa: E402
from bi.configuracao import VISOES, Configuracao  # noqa: E402
from bi.avalista import Avalistas, ConfigAvalista  # noqa: E402
from bi.capa_credito import CapasCredito  # noqa: E402
from bi.credito import Credito  # noqa: E402
from bi.conversas import Conversas, NaoEncontrada, id_valido  # noqa: E402
from bi.devolucoes import Devolucoes  # noqa: E402
from bi.formulas import COLUNAS as COLUNAS_FORMULAS, Formulas  # noqa: E402
from bi.inadimplencia import Inadimplencia  # noqa: E402
from bi.gestao import PRORROGAR, Gestao, SemDados  # noqa: E402
from bi.google_agenda import GoogleAgenda  # noqa: E402
from bi.manejo import ConfigManejo, Manejo  # noqa: E402
from bi.crm import MAX_PLANILHA as MAX_PLANILHA_CUSTOS, ConfigCrm, Crm  # noqa: E402
from bi.arquivos import EXCEL, TIPOS as TIPOS_ARQUIVO  # noqa: E402
from bi.metas import Calculadora  # noqa: E402
from bi.metas_clientes import ClientesDaMeta  # noqa: E402
from bi.notificacoes import Notificacoes  # noqa: E402
from bi.planilhas import PlanilhaMonitorada, ler_metas, ler_metas_produtos  # noqa: E402
from bi.premiacoes import ConfigPremiacoes, Premiacoes  # noqa: E402
from bi.premiacoes_pdf import TIPO as TIPO_PDF  # noqa: E402
from bi.projecoes import NOME_EQUIPE, ConfigProjecoes, Projetor, SemVendedores  # noqa: E402
from bi.publicacao import (ROTA as ROTA_RECEBER, Envio, Recebimento, Recusado, conferir_assinatura,  # noqa: E402
                           gerar_chave)
from bi.gravacao import GravacoesNoERP  # noqa: E402
from bi.gravacao_setor import ConfigCustoPessoal, TrocasDeSetor  # noqa: E402
from bi.liberacao import LiberacoesTemporarias  # noqa: E402
from bi.reanalise import ConfigCredito, Reanalises  # noqa: E402
from bi.serasa import DadosSerasa  # noqa: E402
from bi.custo_pessoal import MAX_BYTES as MAX_PDF_EXTRATO, MAX_PLANILHA, CustoPessoal  # noqa: E402
from bi import custo_pessoal_excel  # noqa: E402
from bi.sincronizacao import MAX_SINAL, ROTA_SINAL, Sincronizacao  # noqa: E402
from bi.sugestao import ConfigSugestao, Sugestao  # noqa: E402
from bi.tabelas_cache import TabelasDoCache  # noqa: E402
from bi.tabelas_painel import TabelasDoPainel  # noqa: E402
from bi.tarefas import Tarefas  # noqa: E402
from bi.uso import LimitesAssistente, RegistroUso, da_pessoa, limites_do_ini  # noqa: E402

log = logging.getLogger("bi")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
# O navegador fechou a conexão (recarregou a página no meio da resposta): não é erro do painel.
CONEXAO_PERDIDA = (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)
# Página Gestão: quem tem a página lê; só o administrador lança e muda campanhas, objetivos e observações. O catálogo
# (vendedores, produtos com a venda de 12 meses e o preço médio da empresa toda…) só serve aos formulários do
# administrador: fica em ROTAS_ADMIN.
ROTAS_GESTAO_LER = ("/api/gestao", "/api/gestao/desempenho", "/api/gestao/desempenho/clientes",
                    "/api/gestao/evolucao", "/api/gestao/vendedor", "/api/gestao/acao", "/api/gestao/catalogo",
                    "/api/gestao/rascunho")
ROTAS_GESTAO_MUDAR = {"/api/gestao/acoes", "/api/gestao/acao/editar", "/api/gestao/acao/encerrar",
                      "/api/gestao/acao/prorrogar", "/api/gestao/acao/arquivar", "/api/gestao/acao/excluir",
                      "/api/gestao/objetivos", "/api/gestao/objetivo/editar", "/api/gestao/objetivo/excluir",
                      "/api/gestao/notas", "/api/gestao/nota/excluir", "/api/gestao/base"}
# Agenda, no topo da página Gestão: quem tem a Gestão lê e muda só as atividades que criou ou faz (bi/agenda.py filtra
# pelo usuário e confere quem pode o quê) e as tarefas de que participa (bi/tarefas.py confere quem pode o quê). Por
# isso não entra em ROTAS_ADMIN, como as rotas que mudam a Gestão.
ROTAS_AGENDA_LER = ("/api/agenda", "/api/agenda/historico", "/api/agenda/pessoas", "/api/agenda/tarefa",
                    "/api/agenda/quadro", "/api/agenda/google")
ROTAS_AGENDA_MUDAR = {"/api/agenda/atividades", "/api/agenda/atividade/editar", "/api/agenda/atividade/encerrar",
                      "/api/agenda/atividade/excluir", "/api/agenda/concluir", "/api/agenda/desfazer",
                      "/api/agenda/proposta", "/api/agenda/tarefas", "/api/agenda/tarefa/editar",
                      "/api/agenda/tarefa/excluir", "/api/agenda/tarefa/concluir", "/api/agenda/tarefa/desfazer",
                      "/api/agenda/tarefa/mover", "/api/agenda/tarefa/justificar", "/api/agenda/subtarefas",
                      "/api/agenda/subtarefa/editar", "/api/agenda/subtarefa/concluir",
                      "/api/agenda/subtarefa/desfazer", "/api/agenda/subtarefa/mover", "/api/agenda/subtarefa/justificar",
                      "/api/agenda/google/ligar", "/api/agenda/google/desconectar", "/api/agenda/google/atualizar"}
# O login com o Google (bi/google_agenda.py), numa janelinha: a resposta é sempre uma página (web/google.html mostra o
# resultado e avisa a agenda), nunca JSON.
ROTAS_GOOGLE_LOGIN = ("/api/agenda/google/entrar", "/api/agenda/google/retorno")
# Só o administrador usa: regras de cálculo, atualização forçada, cadastro de acessos e o que muda na Gestão.
ROTAS_ADMIN = {"/api/config", "/api/config/padrao", "/api/calendario", "/api/atualizar",
               "/api/usuarios", "/api/usuarios/excluir", "/api/projecoes/config", "/api/sugestao/config",
               "/api/sugestao/aprovacao", "/api/sugestao/ajustes", "/api/premiacoes/config", "/api/assistente/config",
               "/api/gestao/config", "/api/gestao/catalogo", "/api/credito/config", "/api/manejo/config",
               "/api/rh/custo/config",
               "/api/manejo/veredito", "/api/crm/config", "/api/crm/custos/importar", "/api/sincronizacao/pedir",
               *ROTAS_GESTAO_MUDAR}
# API pública da Gestão (docs/api_publica.md): só leitura, para o servidor de outro aplicativo. Entra só com a chave que
# /api/v1/entrar devolve (Authorization: Bearer), nunca com o cookie; as rotas do site não aceitam a chave.
PREFIXO_API = "/api/v1/"
ROTAS_API = {"/api/v1/entrar": "POST", "/api/v1/sair": "POST", "/api/v1/eu": "GET", "/api/v1/gestao/quadro": "GET",
             "/api/v1/gestao/campanha": "GET", "/api/v1/gestao/objetivo": "GET", "/api/v1/gestao/vendedor": "GET"}
MAX_CORPO_ENTRAR = 16 * 1024  # o JSON do login pela API
ESPERA_CORPO = 15  # segundos para o corpo do login chegar inteiro
# Cabeçalhos de proxy/túnel: com eles, a conexão não vem desta máquina mesmo chegando por 127.0.0.1.
CABECALHOS_PROXY = ("X-Forwarded-For", "Forwarded", "X-Real-IP", "CF-Connecting-IP")
PAGINAS_HTML = ("/", "/index.html", "/login", "/login.html")
MAX_PDF_SERASA = 10 * 1024 * 1024  # o PDF do Serasa que a página de crédito envia (bi/serasa.py)


def _json_padrao(o):
    if isinstance(o, (dt.date, dt.datetime)):
        return o.isoformat()
    if isinstance(o, set):
        return sorted(o)
    raise TypeError(f"não serializável: {type(o)}")


class Aplicacao:
    def __init__(self, ini: configparser.ConfigParser):
        self.ini = ini
        self.modo = ini.get("publicacao", "modo", fallback="local").strip().lower()
        if self.modo == "coletor":  # o config.ini é o do coletor, que não tem painel (bi/coletor.py)
            raise SystemExit("[publicacao] modo = coletor no config.ini: este é o config do coletor, que lê o ERP e "
                             "manda ao site sem o painel. Rode: python coletor.py")
        if self.modo not in ("local", "vps"):
            raise SystemExit(f"[publicacao] modo = {self.modo!r} no config.ini: use local ou vps")
        self.vps = self.modo == "vps"
        self.cache = Cache(ini, RAIZ)
        if self.vps:  # as planilhas chegam junto com o cache e ficam ao lado dele
            planilhas = {"metas": self.cache.arquivo.parent / "METAS.xlsx",
                         "metas_produtos": self.cache.arquivo.parent / "METAS PRODUTOS.xlsx"}
        else:
            planilhas = {"metas": Path(ini.get("planilhas", "metas")),
                         "metas_produtos": Path(ini.get("planilhas", "metas_produtos"))}
        self.metas = PlanilhaMonitorada(planilhas["metas"], ler_metas)
        self.metas_produtos = PlanilhaMonitorada(planilhas["metas_produtos"], ler_metas_produtos)
        # Banco PostgreSQL ([postgres] no config.ini): usuários, regras, conversas e uso do Assistente. Nada aqui
        # conecta: a extração e o envio ao VPS (vigiar_em_segundo_plano) seguem mesmo com o banco fora do ar.
        self.banco = Banco(ini, raiz=RAIZ)
        if not self.vps:  # o PC registra a carteira a cada extração; o VPS recebe o histórico pronto no cache
            self.cache.carteira = Carteira(self.banco)
        self.usuarios = Usuarios(self.banco)
        self.configuracao = Configuracao(self.banco)
        # As metas aprovadas na Sugestão de Metas valem por cima das planilhas (do mesmo vendedor e mês) para tudo que
        # lê as metas pela Calculadora; o envio e o recebimento das planilhas continuam com os arquivos.
        self.metas_aprovadas = MetasAprovadas(self.banco)
        self.calc = Calculadora(self.cache, MetasComAprovadas(self.metas, self.metas_aprovadas, "metas"),
                                MetasComAprovadas(self.metas_produtos, self.metas_aprovadas, "produtos"),
                                self.configuracao)
        self.config_projecoes = ConfigProjecoes(self.banco)
        self.projetor = Projetor(self.calc, self.config_projecoes)
        self.credito = Credito(self.cache, self.projetor._nomes_vendedores)
        # As reanálises de crédito e os dados do Serasa ficam só no banco do site (no PC, a página avisa e não grava). As
        # regras do crédito (o prazo mínimo entre reanálises e a validade do Serasa) são do administrador.
        self.config_credito = ConfigCredito(self.banco)
        self.serasa = DadosSerasa(self.banco, self.credito, self.vps, self.config_credito)
        # As capas de análise de crédito (cadastro novo ou reanálise), também só no site. Ligadas às reanálises nos
        # dois sentidos: a página do cliente mostra as capas, e a capa de reanálise respeita o prazo mínimo.
        self.capas = CapasCredito(self.banco, self.credito, self.serasa, self.vps)
        self.reanalises = Reanalises(self.banco, self.credito, self.vps, config=self.config_credito, serasa=self.serasa,
                                     capas=self.capas)
        self.capas.reanalises = self.reanalises
        # A gravação do limite e do prazo no ERP, pedida na página do cliente por quem o administrador marcar (só no
        # site): o pedido vai ao coletor na resposta do sinal dele, assinado com a chave do envio dos dados.
        self.gravacoes = GravacoesNoERP(self.banco, self.credito, self.config_credito,
                                        ini.get("publicacao", "chave", fallback="").strip(), self.vps)
        self.gravacoes.reanalises = self.reanalises
        self.reanalises.gravacoes = self.gravacoes
        # As liberações temporárias (limite ou prazo só para uma venda, que voltam ao normal dois dias úteis depois): a ida e
        # a volta vão pelos pedidos de gravação, e o dia útil sai do calendário das regras das Metas.
        self.liberacoes = LiberacoesTemporarias(self.banco, self.credito, self.gravacoes, self.configuracao, self.vps)
        self.gravacoes.liberacoes = self.liberacoes
        self.reanalises.liberacoes = self.liberacoes
        # Os contratos de avalista (botão "Avalista" da página de crédito), também só no site; os dados da Mais Vida
        # que saem neles são do administrador (tabela regras).
        self.avalistas = Avalistas(self.banco, self.credito, ConfigAvalista(self.banco), self.vps)
        self.conversas = Conversas(self.banco)
        # Os limites do Assistente (gasto total; perguntas e gasto de cada pessoa) são do administrador, na tabela
        # regras; até ele salvar, valem os de [ia] no config.ini.
        self.assistente = Assistente(ini, self.calc, self.projetor._nomes_vendedores, RegistroUso(self.banco),
                                     conversas=self.conversas, reanalises=self.reanalises,
                                     limites=LimitesAssistente(self.banco, limites_do_ini(ini)))
        # As regras de cada página em texto (o começo de cada módulo de cálculo), para o Assistente explicar as contas.
        self.formulas = Formulas()
        self.gestao = Gestao(self.banco, self.calc, self.assistente)
        # Na página Metas, a meta de venda do dia (a expectativa diária da Gestão) no lugar do "necessário por dia útil"
        self.calc.expectativa = self.gestao.expectativa_do_dia
        self.config_sugestao = ConfigSugestao(self.banco)
        # Os faturamentos das áreas do BA saem dos dias de atendimento que a Gestão guarda; os ajustes de volume da
        # página ficam no banco (e mudam junto a meta aprovada).
        self.sugestao = Sugestao(self.calc, self.config_sugestao, self.gestao._areas, self.projetor._nomes_vendedores,
                                 self.metas_aprovadas, AjustesVolume(self.banco))
        self.config_premiacoes = ConfigPremiacoes(self.banco)
        self.premiacoes = Premiacoes(self.calc, self.config_premiacoes, self.projetor._nomes_vendedores)
        # Página Devoluções e o Parecer de Devoluções em PDF: só leem o cache (sem regras próprias no banco).
        self.devolucoes = Devolucoes(self.calc, self.projetor._nomes_vendedores)
        # Página Inadimplência: as parcelas em atraso, parcela a parcela. Também só lê o cache.
        self.inadimplencia = Inadimplencia(self.calc, self.projetor._nomes_vendedores)
        # Custo Pessoal do RH: os extratos mensais da folha e o setor de cada pessoa, só no banco do site (no PC, a
        # página avisa e não grava).
        self.custo_pessoal = CustoPessoal(self.banco, self.vps)
        # A troca de setor do Custo Pessoal: no BI e, para quem é da Laticínio, no cadastro do ERP pelo coletor (como o
        # limite e o prazo do crédito). Quem pode gravar no ERP é marcado pelo administrador (ConfigCustoPessoal).
        self.config_custo = ConfigCustoPessoal(self.banco)
        self.trocas_setor = TrocasDeSetor(self.banco, self.cache, self.config_custo,
                                          ini.get("publicacao", "chave", fallback="").strip(), self.vps)
        # Manejo da Base: as listas do mês, as justificativas e os vereditos ficam só no banco do site (no PC, a página
        # avisa e nada é montado). As regras (a campanha ligada, os dias, o prazo e a central) são do administrador.
        self.config_manejo = ConfigManejo(self.banco)
        self.manejo = Manejo(self.banco, self.calc, self.config_manejo, self.projetor._nomes_vendedores, self.vps)
        # O que o Assistente lê do banco do painel (tarefas, crédito, manejo, usuários...), com o corte de cada página.
        self.tabelas_painel = TabelasDoPainel(self.banco, self.credito, self.usuarios, self.manejo)
        # As tabelas do cache do ERP que ficam fora do recorte do Assistente (brindes, pedidos um a um, parcelas, comissão...),
        # também com o corte de cada página; a de promotor usa a ligação promotor → vendedor de Premiações › Configurar.
        self.tabelas_cache = TabelasDoCache(self.calc, lambda: {
            x["promotor"]: x["vendedor"] for x in self.config_premiacoes.atual()["comissao"]["promotores"]})
        # CRM: a nota de 0 a 100 de cada cliente (aderência, pontualidade, mix e rentabilidade), calculada do cache. As
        # regras, o mix ideal de cada segmento e os custos industriais são do administrador (tabela regras).
        self.config_crm = ConfigCrm(self.banco)
        self.crm = Crm(self.calc, self.config_crm, self.projetor._nomes_vendedores)
        # As listas de clientes dos cards da página Metas (não atendidos e fora do mix ideal do CRM).
        self.metas_clientes = ClientesDaMeta(self.calc, self.config_crm, self.projetor._nomes_vendedores)
        self.gestao.listas_clientes = self.metas_clientes  # as mesmas listas no painel de desempenho
        # O Google Agenda de cada pessoa (só leitura, onde [google] tem a chave: no site): aparece na agenda e ocupa
        # horários das tarefas e atividades.
        self.google = GoogleAgenda(self.banco, ini)
        self.agenda = Agenda(self.banco, self.configuracao, google=self.google)
        self.tarefas = Tarefas(self.banco, self.configuracao, google=self.google)  # as regras: o calendário
        self.notificacoes = Notificacoes(self.banco)
        self.tentativas = LimiteTentativas()  # o login do site e o da API pública contam juntos
        # API pública ([api] no config.ini). Os padrões ficam aqui: o deploy não leva o config.exemplo.ini ao VPS.
        self.api_ativa = ini.get("api", "ativa", fallback="sim").strip().lower() not in ("nao", "não", "false", "0",
                                                                                          "off", "no")
        self.validade_chave = ini.getint("api", "validade_dias", fallback=90)
        if not 1 <= self.validade_chave <= 3650:
            raise SystemExit(f"[api] validade_dias = {self.validade_chave} no config.ini: use de 1 a 3650 dias")
        self.limite_api = LimiteApi()
        self.envio = None if self.vps else Envio(ini, self.cache, planilhas)
        self.recebimento = (Recebimento(ini, self.cache, {"metas": self.metas, "metas_produtos": self.metas_produtos})
                            if self.vps else None)
        # Página Sincronização: o sinal do coletor, o pedido de uma leitura na hora e o histórico (só no site).
        self.sincronizacao = Sincronizacao(self.banco, self.cache, self.vps)
        self.sincronizacao.gravacoes = self.gravacoes  # as ordens de gravação vão na resposta do sinal
        self.sincronizacao.trocas_setor = self.trocas_setor  # e as da troca de setor, depois das do crédito
        self._ultima_verificacao = 0.0

    def vigiar_em_segundo_plano(self) -> None:
        """Onde a leitura do Google Agenda está ligada (no site), relê as agendas conectadas. No PC: percebe a cópia
        nova do banco e envia ao VPS mesmo sem nenhum navegador aberto."""
        self.google.vigiar()
        if self.vps:
            return

        def laco():
            while True:
                try:
                    self.verificar_copia_nova()
                    self.envio.verificar()
                except Exception:
                    log.exception("falha na verificação em segundo plano")
                time.sleep(30)

        threading.Thread(target=laco, name="vigia", daemon=True).start()

    def depois_de_receber(self, tamanho: int | None = None) -> None:
        """No site, logo depois de trocar o cache pelo que chegou do coletor ou do computador da empresa: registra a
        sincronização (página Sincronização) e atualiza as listas do Manejo da Base com os dados novos. Em outra thread
        e sem deixar erro escapar: o recebimento dos dados não pode esperar nem depender do banco (se falhar aqui, a
        lista é atualizada na próxima leitura da página)."""
        info = dict(self.cache.info)

        def atualizar():
            try:
                self.sincronizacao.recebido(info, tamanho)
            except BancoForaDoAr as e:
                log.warning("sincronização: banco fora do ar; esta chegada dos dados fica fora do histórico (%s)", e)
            except Exception:
                log.exception("sincronização: falha ao registrar a chegada dos dados")
            try:
                self.manejo.sincronizar()
            except BancoForaDoAr as e:
                log.warning("manejo: banco fora do ar; a lista fica para a próxima leitura da página (%s)", e)
            except Exception:
                log.exception("manejo: falha ao atualizar a lista depois de receber os dados")

        threading.Thread(target=atualizar, name="manejo", daemon=True).start()

    def recebido_em(self) -> str | None:
        try:
            return dt.datetime.fromtimestamp(self.cache.arquivo.stat().st_mtime).isoformat(timespec="minutes")
        except OSError:
            return None

    def verificar_copia_nova(self) -> None:
        """Se a cópia do banco mudou desde a última extração, atualiza sozinho (no máximo a cada 60 s)."""
        agora = time.time()
        if agora - self._ultima_verificacao < 60:
            return
        self._ultima_verificacao = agora
        if self.cache.desatualizado() and not self.cache.estado["atualizando"]:
            log.info("cópia do banco mais nova encontrada; atualizando o cache")
            self.cache.atualizar_em_segundo_plano()

    def estado(self) -> dict:
        atualizacao = self.cache.estado
        if self.vps:
            if not self.cache.pronto():
                atualizacao = {**atualizacao, "etapa": "Aguardando o primeiro envio do computador da empresa"}
        else:
            self.verificar_copia_nova()
        return {
            "modo": self.modo,
            "pronto": self.cache.pronto(),
            "atualizacao": atualizacao,
            "data_ref": self.cache.info.get("data_ref"),
            "extraido_em": self.cache.info.get("extraido_em"),
            "banco_copia": self.cache.info.get("banco_copia"),
            "origem": self.cache.info.get("origem"),  # "coletor": o ERP foi lido direto, e não de uma cópia
            "recebido_em": self.recebido_em() if self.vps else None,
            "envio": self.envio.estado if self.envio and self.envio.ativo else None,
            "avisos": self.calc.avisos() if self.cache.pronto() else [],
        }


class Manipulador(BaseHTTPRequestHandler):
    app: Aplicacao = None  # definido em main()
    server_version = "BIMetasMaisVida/1.0"

    def log_message(self, fmt, *args):
        log.debug("%s - %s", self.address_string(), fmt % args)

    # --- respostas -----------------------------------------------------------------------
    def _json(self, dados, status=HTTPStatus.OK, cookie: str | None = None, cabecalhos: dict | None = None):
        """cabecalhos: os extras da API pública (WWW-Authenticate, Retry-After, Allow)."""
        corpo = json.dumps(dados, ensure_ascii=False, default=_json_padrao).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        for nome, valor in (cabecalhos or {}).items():
            self.send_header(nome, valor)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _redireciona(self, destino: str):
        self.send_response(HTTPStatus.FOUND)
        self.send_header("Location", destino)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _erro(self, mensagem, status=HTTPStatus.BAD_REQUEST, cabecalhos: dict | None = None):
        self._json({"erro": mensagem}, status, cabecalhos=cabecalhos)

    def _banco_fora_do_ar(self, e: BancoForaDoAr):
        log.warning("banco de dados fora do ar em %s: %s", self.path, e)
        return self._erro(e.aviso, HTTPStatus.SERVICE_UNAVAILABLE)

    def _arquivo(self, caminho: Path):
        try:
            caminho = caminho.resolve()
            caminho.relative_to(WEB.resolve())
        except ValueError:
            return self._erro("não encontrado", HTTPStatus.NOT_FOUND)
        if not caminho.is_file():
            return self._erro("não encontrado", HTTPStatus.NOT_FOUND)
        corpo = caminho.read_bytes()
        tipo = mimetypes.guess_type(caminho.name)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo == "application/javascript":
            tipo += "; charset=utf-8"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _baixavel(self, corpo: bytes, tipo: str, nome: str):
        """Arquivo para baixar. O nome com acentos vai em filename* (RFC 6266); filename leva a versão sem acento."""
        simples = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().replace('"', "")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Disposition", f"attachment; filename=\"{simples}\"; filename*=UTF-8''{quote(nome)}")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _corpo_json(self) -> dict:
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho > 5_000_000:
            raise ValueError("requisição grande demais")
        return json.loads(self.rfile.read(tamanho) or b"{}")

    # --- acesso --------------------------------------------------------------------------
    def _usuario(self) -> dict | None:
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie") or "")
        except CookieError:
            return None
        sessao = cookies.get(COOKIE)
        return self.app.usuarios.da_sessao(sessao.value if sessao else None)

    def _local(self) -> bool:
        """Conexão feita nesta máquina (e não repassada por um proxy ou túnel)."""
        return (self.client_address[0] in ("127.0.0.1", "::1")
                and not any(self.headers.get(c) for c in CABECALHOS_PROXY))

    def _ip(self) -> str:
        """IP de quem pediu. No VPS tudo chega pelo Caddy; sem isto, 20 senhas erradas de qualquer pessoa
        bloqueariam o login de todo mundo (todos teriam o IP do Caddy)."""
        if self.app.vps and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[-1].strip()
        return self.client_address[0]

    def _mesma_origem(self) -> bool:
        """Barra POST vindo de outro site (o navegador manda Origin nesses pedidos)."""
        origem = self.headers.get("Origin")
        return not origem or urlparse(origem).netloc == self.headers.get("Host")

    def _cookie_login(self, id_: int, lembrar: bool) -> str:
        valor, duracao = self.app.usuarios.criar_sessao(id_, lembrar)
        return f"{COOKIE}={valor}; Path=/; HttpOnly; SameSite=Lax" + (f"; Max-Age={duracao}" if lembrar else "")

    def _autorizado(self, usuario: dict | None, caminho: str) -> bool:
        if usuario is None:
            self._erro("faça login para continuar", HTTPStatus.UNAUTHORIZED)
            return False
        if caminho in ROTAS_ADMIN and not eh_admin(usuario):
            self._erro("só administradores podem fazer isso", HTTPStatus.FORBIDDEN)
            return False
        return True

    def _sessao(self, usuario: dict | None) -> dict:
        if usuario:
            usuario = {**usuario, "visoes": visoes_permitidas(usuario), "paginas": paginas_permitidas(usuario)}
        return {"usuario": usuario, "primeiro_acesso": self.app.usuarios.vazio(), "local": self._local(),
                "modo": self.app.modo}

    def _login(self, corpo: dict):
        login = str(corpo.get("login") or "").strip().lower()
        ip = self._ip()
        espera = self.app.tentativas.espera(login, ip)
        if espera:
            return self._erro(f"muitas tentativas erradas; tente de novo em {math.ceil(espera / 60)} min",
                              HTTPStatus.TOO_MANY_REQUESTS)
        usuario = self.app.usuarios.autenticar(login, str(corpo.get("senha") or ""))
        if not usuario:
            self.app.tentativas.falhou(login, ip)
            log.warning("login recusado para %r (%s)", login, ip)
            return self._erro("usuário ou senha incorretos", HTTPStatus.UNAUTHORIZED)
        self.app.tentativas.acertou(login)
        log.info("login de %s (%s)", login, ip)
        return self._json({"ok": True}, cookie=self._cookie_login(usuario["id"], bool(corpo.get("lembrar"))))

    def _primeiro_acesso(self, corpo: dict):
        if not self.app.usuarios.vazio():
            return self._erro("o administrador já foi criado; entre com usuário e senha", HTTPStatus.CONFLICT)
        if not self._local():
            return self._erro("o primeiro acesso só pode ser criado no computador onde o painel está instalado",
                              HTTPStatus.FORBIDDEN)
        u = self.app.usuarios.salvar({**corpo, "papel": "admin", "ativo": True}, primeiro=True)
        log.info("administrador %s criado no primeiro acesso", u["login"])
        return self._json({"ok": True}, cookie=self._cookie_login(u["id"], False))

    def _salvar_usuario(self, eu: dict, corpo: dict):
        original = corpo.get("login_original") or None
        dados = corpo.get("usuario") or {}
        if original == eu["login"] and (dados.get("papel") != "admin" or not dados.get("ativo", True)):
            raise ValueError("você não pode tirar o próprio acesso de administrador; peça a outro administrador")
        u = self.app.usuarios.salvar(dados, original)
        log.info("%s %s o acesso de %s", eu["login"], "alterou" if original else "criou", u["login"])
        # Quem altera o próprio usuário (nome, login ou senha) continua conectado.
        cookie = self._cookie_login(u["id"], eu["lembrar"]) if original == eu["login"] else None
        return self._json({"ok": True, "usuario": u, "usuarios": self.app.usuarios.listar()}, cookie=cookie)

    def _visualizadores(self) -> dict:
        """Quem a configuração de Metas lista em "Abas por usuário" (as abas de cada um; o administrador vê tudo).
        Cada um vem com os vendedores do acesso (escopo, da tela Usuários), para a tela avisar da aba sem nenhum, e
        nomes traz o nome dos vendedores das listas de "só alguns"."""
        usuarios = [u for u in self.app.usuarios.listar() if u["papel"] != "admin"]
        ids = {v for u in usuarios if (u["escopo"] or {}).get("modo") == "alguns" for v in u["escopo"]["vendedores"]}
        nomes = {}
        if ids and self.app.cache.pronto():
            todos = self.app.projetor._nomes_vendedores()
            nomes = {v: todos[v] for v in ids if v in todos}
        return {
            "usuarios": usuarios,
            "visoes": [{"id": k, "titulo": v["titulo"], "grupos": v["grupos"]} for k, v in VISOES.items()],
            "nomes": nomes,
        }

    def _config_usuarios(self) -> dict:
        """A tela Usuários: as pessoas, as páginas e, para escolher os vendedores do acesso, as equipes e a lista de
        vendedores (sem a cópia do banco ainda, a lista vem vazia, com o aviso). Para as notas das páginas: as abas de
        Metas e os supervisores das Premiações (nome e estado)."""
        vendedores, aviso = [], None
        if self.app.cache.pronto():
            vendedores = self.app.assistente.catalogo_vendedores(com_metas=True)
        else:
            aviso = "A lista de vendedores aparece depois da primeira cópia do banco do ERP."
        supervisores = [{k: s[k] for k in ("id", "nome", "estado")}
                        for s in self.app.config_premiacoes.atual()["supervisores"]["lista"]]
        return {"usuarios": self.app.usuarios.listar(),
                "paginas": [{"id": k, "titulo": v} for k, v in PAGINAS.items()],
                "setores": [{"id": k, "nome": v} for k, v in SETORES.items()],
                "equipes": [{"id": e, "nome": NOME_EQUIPE.get(e, e)} for e in EQUIPES],
                "visoes": [{"id": k, "titulo": v["titulo"], "grupos": v["grupos"]} for k, v in VISOES.items()],
                "supervisores_premiacoes": supervisores,
                "vendedores": vendedores, "aviso_vendedores": aviso, "data_ref": self.app.cache.info.get("data_ref")}

    def _config_projecoes(self) -> dict:
        """Configuração da página Projeções: os vendedores da página."""
        return self.app.projetor.catalogo()

    def _config_assistente(self) -> dict:
        """Configuração da página Assistente: o uso dos últimos 30 dias e os limites, com as pessoas que usam a página
        (ativas e com o Assistente no acesso), o uso de hoje e do mês de cada uma e o limite que vale para ela."""
        a = self.app.assistente
        cfg = a.limites.atual()
        uso = a.registro.por_pessoa()
        zero = {"perguntas_dia": 0, "custo_dia": 0.0, "perguntas_mes": 0, "custo_mes": 0.0}
        pessoas = []
        for u in self.app.usuarios.listar():
            if not u["ativo"] or "assistente" not in paginas_permitidas(u):
                continue
            vale, proprio = da_pessoa(cfg, u)
            pessoas.append({"id": u["id"], "login": u["login"], "nome": u["nome"], "papel": u["papel"],
                            "uso": uso.get(u["id"], zero), "limite": vale, "proprio": proprio})
        return {"uso": a.uso(), "limites": {"config": cfg, "padrao_ini": a.limites.padrao, "ultima": a.limites.ultima()},
                "pessoas": pessoas, "data_ref": self.app.cache.info.get("data_ref")}

    def _salvar_config_assistente(self, usuario: dict, corpo: dict):
        """Os limites do Assistente: valem na próxima pergunta de cada pessoa."""
        cfg = self.app.assistente.limites.salvar(corpo.get("config") or {}, usuario)
        log.info("%s salvou os limites do Assistente: total %s/dia e %s/mês, padrão %s, %d com limite próprio",
                 usuario["login"], cfg["total_dia"], cfg["total_mes"], cfg["padrao"], len(cfg["usuarios"]))
        return self._json({"ok": True, **self._config_assistente()})

    def _config_gestao(self) -> dict:
        """Configuração da página Gestão: os dias de atendimento das áreas comerciais (efetividade)."""
        return {"data_ref": self.app.cache.info.get("data_ref"), **self.app.gestao.config_areas()}

    def _salvar_config_gestao(self, usuario: dict, corpo: dict):
        """Os dias de atendimento das áreas, numa transação só: ou grava tudo, ou nada."""
        with self.app.banco.conexao() as con:
            self.app.gestao.definir_areas(usuario, corpo.get("areas") or {}, con)
        log.info("%s salvou a configuração da Gestão", usuario["login"])
        return self._json({"ok": True, **self._config_gestao()})

    def _ids(self, usuario: dict) -> frozenset[int] | None:
        """Os vendedores do acesso (tela Usuários) como códigos, para as contas que filtram só por vendedor (Metas e
        Crédito): os das equipes, se for o caso, saem das regras de Metas, como no Assistente e na Gestão. None = todos."""
        vendedores, equipes = escopo_vendedores(usuario)
        if vendedores is None and equipes is None:
            return None
        return self.app.assistente.ids_do_escopo(vendedores, equipes)

    def _visoes_do_acesso(self, usuario: dict) -> list[str]:
        """As abas de Metas que a pessoa vê: as liberadas na configuração da página que têm algum vendedor do acesso
        dela (a aba sem nenhum fica escondida, em vez de aparecer vazia). Com "só alguns", contam só os vendedores da
        planilha de metas (quem não tem meta não aparece em aba nenhuma)."""
        visoes = visoes_permitidas(usuario)
        vendedores, equipes = escopo_vendedores(usuario)
        if vendedores is None and equipes is None:
            return visoes
        if vendedores is not None:
            regras = self.app.calc.regras()
            planilha = {m["id_vendedor"] for m in self.app.calc.metas.dados()}
            equipes = {regras.grupo_vendedor(v) for v in vendedores if v in planilha}
        return [v for v in visoes if equipes & set(VISOES[v]["grupos"])]

    def _pode_gestao(self, usuario: dict) -> bool:
        if "gestao" in paginas_permitidas(usuario):
            return True
        self._erro("seu acesso não inclui a página Gestão", HTTPStatus.FORBIDDEN)
        return False

    def _pode_equipe(self, usuario: dict) -> bool:
        """A Gestão do Comercial (a equipe de vendedores, as campanhas e o desempenho). A agenda, que é de todos os
        setores, fica só com _pode_gestao."""
        if not self._pode_gestao(usuario):
            return False
        if ve_equipe_comercial(usuario):
            return True
        self._erro("a Gestão do seu setor não mostra a equipe de vendas", HTTPStatus.FORBIDDEN)
        return False

    def _ler_gestao(self, usuario: dict, caminho: str, q: dict):
        if not self._pode_equipe(usuario):
            return
        gestao, escopo = self.app.gestao, escopo_vendedores(usuario)
        if caminho == "/api/gestao":  # o quadro de uma região (sem região: a primeira do acesso)
            return self._json(gestao.quadro(usuario, escopo, q.get("regiao")))
        if caminho == "/api/gestao/desempenho":  # o painel de desempenho; periodo: ultimo_dia, semana ou hoje
            return self._json(gestao.desempenho(usuario, escopo, q.get("regiao"), q.get("periodo")))
        if caminho == "/api/gestao/desempenho/clientes":  # a lista de clientes de uma linha do painel; lista:
            # positivacao, atendimentos, mussarela ou outras; vendedor: um da equipe (vazio = a equipe toda)
            return self._json(gestao.desempenho_clientes(usuario, escopo, q.get("regiao"), q.get("periodo"),
                                                         q.get("lista"), q.get("vendedor")))
        if caminho == "/api/gestao/evolucao":  # a evolução mensal do painel; vendedor: um só (vazio = a equipe)
            return self._json(gestao.evolucao(usuario, escopo, q.get("regiao"), q.get("vendedor")))
        if caminho == "/api/gestao/vendedor":  # o histórico interno de um vendedor
            return self._json(gestao.historico(usuario, escopo, q.get("id")))
        if caminho == "/api/gestao/acao":  # campanha ou objetivo; abrir: area, segmento ou produto (vazio = nenhuma)
            return self._json(gestao.detalhe(usuario, escopo, q.get("id"), q.get("abrir", "padrao")))
        if caminho == "/api/gestao/catalogo":
            return self._json(gestao.catalogo(escopo))
        # /api/gestao/rascunho: o rascunho que o Assistente montou numa conversa da pessoa, para revisar na página
        rascunho = self.app.conversas.rascunho(usuario["id"], q.get("id"))
        if rascunho is None:
            raise NaoEncontrada("rascunho não encontrado; peça de novo ao Assistente")
        lancada = gestao.criadas_por_rascunho(usuario, [rascunho["id"]]).get(rascunho["id"])
        return self._json({"rascunho": rascunho, "acao": lancada})

    def _mudar_gestao(self, usuario: dict, caminho: str, corpo: dict):
        if not self._pode_equipe(usuario):
            return
        gestao = self.app.gestao
        if caminho in ("/api/gestao/acoes", "/api/gestao/objetivos"):
            tipo = "acao" if caminho == "/api/gestao/acoes" else "objetivo"
            r = gestao.criar(usuario, corpo.get(tipo) or {}, tipo, corpo.get("rascunho"))
            if not r["ja_existia"]:
                log.info("%s lançou %s %s%s", usuario["login"], "a campanha" if tipo == "acao" else "o objetivo", r["id"],
                         " (rascunho do Assistente)" if corpo.get("rascunho") else "")
            return self._json({"ok": True, **r})
        if caminho == "/api/gestao/base":  # a prévia da base dos vendedores no formulário da campanha (não grava)
            return self._json(gestao.previa_base(usuario, corpo.get("campanha") or {}, corpo.get("ids")))
        if caminho == "/api/gestao/notas":
            return self._json({"ok": True, "evento": gestao.anotar(usuario, corpo.get("id_vendedor"), corpo.get("texto"))})
        if caminho == "/api/gestao/nota/excluir":
            gestao.excluir_nota(usuario, corpo.get("id"))
            return self._json({"ok": True})
        id_ = corpo.get("id")
        tipo = "objetivo" if caminho.startswith("/api/gestao/objetivo/") else "acao"
        oque = caminho.rsplit("/", 1)[-1]
        if oque == "editar":
            gestao.atualizar(usuario, id_, corpo.get(tipo) or {}, tipo)
        elif oque == "encerrar":
            gestao.encerrar(usuario, id_)
            log.info("%s encerrou a campanha %s", usuario["login"], id_)
        elif oque == "prorrogar":
            gestao.prorrogar(usuario, id_, corpo.get("dias", PRORROGAR))
            log.info("%s prorrogou a campanha %s", usuario["login"], id_)
        elif oque == "arquivar":
            gestao.arquivar(usuario, id_, corpo.get("arquivada", True) is not False)
        else:  # excluir
            gestao.excluir(usuario, id_)
            log.info("%s excluiu %s %s", usuario["login"], "a campanha" if tipo == "acao" else "o objetivo", id_)
        return self._json({"ok": True})

    def _pode_credito(self, usuario: dict) -> bool:
        if "credito" in paginas_permitidas(usuario):
            return True
        self._erro("seu acesso não inclui a página Reavaliação de Crédito", HTTPStatus.FORBIDDEN)
        return False

    def _mudar_reanalise(self, usuario: dict, caminho: str, corpo: dict):
        """Registrar uma reanálise de crédito (quem tem a página) ou excluir uma (quem registrou ou um administrador);
        a resposta traz a lista nova do cliente. Com "gravar": registra e já pede a gravação do liberado no ERP
        (bi/gravacao.py confere quem pode); a resposta diz, em "gravar", se o pedido foi feito."""
        if not self._pode_credito(usuario):
            return
        if caminho == "/api/credito/reanalise/excluir":  # quem registrou ou um administrador (bi/reanalise.py)
            r = self.app.reanalises.excluir(usuario, corpo.get("id"))
            log.info("%s excluiu a reanálise de crédito %s", usuario["login"], corpo.get("id"))
            return self._json({"ok": True, **r})
        self.app.credito.conferir_cliente(corpo.get("cliente"), self._ids(usuario))
        r = self.app.reanalises.registrar(usuario, corpo)
        if not r["ja_existia"]:
            log.info("%s registrou a reanálise de crédito %s (cliente %s)", usuario["login"], r["id"], corpo.get("cliente"))
        if corpo.get("gravar") is True:  # "Registrar reanálise e gravar no ERP": registrada; a gravação pode não dar
            r = self.app.gravacoes.depois_de_registrar(usuario, r, corpo)
            if r["gravar"].get("motivo"):
                log.info("reanálise %s registrada sem a gravação no ERP: %s", r["id"], r["gravar"]["motivo"])
        return self._json({"ok": True, **r})

    def _gravar_no_erp(self, usuario: dict, corpo: dict):
        """Pedir a gravação do limite e do prazo da decisão mais recente do cliente no ERP (quem tem a página e foi
        marcado pelo administrador em Configurar: bi/gravacao.py confere); a resposta traz a lista nova do cliente."""
        if not self._pode_credito(usuario):
            return
        self.app.credito.conferir_cliente(corpo.get("cliente"), self._ids(usuario))
        return self._json({"ok": True, **self.app.gravacoes.pedir(usuario, corpo)})

    def _mudar_liberacao(self, usuario: dict, caminho: str, corpo: dict):
        """A liberação temporária de limite e prazo (bi/liberacao.py, que confere quem pode): criar, mandar voltar ao
        normal agora, e tentar de novo ou dar por resolvida a que precisa de atenção. A resposta traz a lista nova do
        cliente."""
        if not self._pode_credito(usuario):
            return
        liberacoes = self.app.liberacoes
        if caminho == "/api/credito/liberacao":
            self.app.credito.conferir_cliente(corpo.get("cliente"), self._ids(usuario))
            return self._json({"ok": True, **liberacoes.liberar(usuario, corpo)})
        if caminho == "/api/credito/liberacao/voltar":
            return self._json({"ok": True, **liberacoes.voltar_agora(usuario, corpo.get("id"), self._ids(usuario))})
        return self._json({"ok": True, **liberacoes.resolver(usuario, corpo.get("id"), corpo.get("como"),
                                                             self._ids(usuario))})

    def _config_credito(self, cfg: dict | None = None) -> dict:
        """As regras do crédito para a tela de configuração (só o administrador), com as pessoas que têm a página de
        crédito: é entre elas que ele marca quem pode gravar o limite e o prazo no ERP."""
        pessoas = [{"id": u["id"], "nome": u["nome"], "login": u["login"], "admin": u["papel"] == "admin"}
                   for u in self.app.usuarios.listar()
                   if u["ativo"] and (u["papel"] == "admin" or "credito" in (u["paginas"] or []))]
        return {"config": cfg or self.app.config_credito.atual(), "ativo": self.app.vps, "pessoas": pessoas}

    def _mudar_serasa(self, usuario: dict, caminho: str, q: dict):
        """Enviar o PDF do Serasa de um cliente (o corpo é o PDF; cliente e confirmar no endereço) ou excluir um envio
        (quem enviou ou um administrador); a resposta traz a lista nova do cliente."""
        if not self._pode_credito(usuario):
            return
        if caminho == "/api/credito/serasa/excluir":  # quem enviou ou um administrador (bi/serasa.py)
            corpo = self._corpo_json()
            if corpo.get("cliente") not in (None, ""):  # a lista que volta é a do cliente da página
                self.app.credito.conferir_cliente(corpo.get("cliente"), self._ids(usuario))
            r = self.app.serasa.excluir(usuario, corpo.get("id"), corpo.get("cliente"))
            log.info("%s excluiu os dados do Serasa %s", usuario["login"], corpo.get("id"))
            return self._json({"ok": True, **r})
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho > MAX_PDF_SERASA:
            raise ValueError(f"o arquivo passou de {MAX_PDF_SERASA // (1024 * 1024)} MB")
        conteudo = self.rfile.read(tamanho) if tamanho else b""
        self.app.credito.conferir_cliente(q.get("cliente"), self._ids(usuario))
        r = self.app.serasa.enviar(usuario, q.get("cliente"), conteudo, q.get("confirmar") == "1")
        if "confirmar" in r:
            return self._json({"ok": False, **r})
        if not r["ja_existia"]:
            log.info("%s enviou os dados do Serasa %s (cliente %s)", usuario["login"], r["id"], q.get("cliente"))
        return self._json({"ok": True, **r})

    def _mudar_capa(self, usuario: dict, caminho: str):
        """A capa de análise de crédito (bi/capa_credito.py), para quem tem a página de crédito: enviar o PDF do Serasa
        de um cadastro novo (o corpo é o PDF; na reanálise, vale o envio do Serasa do cliente), calcular a capa sem
        gravar, registrar ou excluir (quem registrou ou um administrador)."""
        if not self._pode_credito(usuario):
            return
        ids = self._ids(usuario)
        if caminho == "/api/credito/capa/serasa":
            tamanho = int(self.headers.get("Content-Length") or 0)
            if tamanho > MAX_PDF_SERASA:
                raise ValueError(f"o arquivo passou de {MAX_PDF_SERASA // (1024 * 1024)} MB")
            conteudo = self.rfile.read(tamanho) if tamanho else b""
            r = self.app.capas.enviar_serasa(usuario, conteudo, ids)
            if not r["ja_existia"]:
                log.info("%s enviou o Serasa %s de um cadastro novo (capa)", usuario["login"], r["serasa"]["id"])
            return self._json({"ok": True, **r})
        corpo = self._corpo_json()
        if caminho == "/api/credito/capa/calcular":  # com "editar": a capa registrada que está sendo editada
            if corpo.get("editar") not in (None, ""):
                return self._json(self.app.capas.analisar_edicao(corpo, usuario, ids))
            return self._json(self.app.capas.analisar(corpo, usuario, ids))
        if caminho == "/api/credito/capa/editar":  # quem registrou ou um administrador (bi/capa_credito.py)
            r = self.app.capas.editar(usuario, corpo, ids)
            if not r["ja_existia"]:
                log.info("%s editou a capa de análise de crédito %s (versão nova %s)", usuario["login"], corpo.get("id"),
                         r["id"])
            return self._json({"ok": True, **r})
        if caminho == "/api/credito/capa/excluir":
            r = self.app.capas.excluir(usuario, corpo.get("id"), ids)
            log.info("%s excluiu a capa de análise de crédito %s", usuario["login"], corpo.get("id"))
            return self._json({"ok": True, **r})
        r = self.app.capas.registrar(usuario, corpo, ids)
        if not r["ja_existia"]:
            log.info("%s registrou a capa de análise de crédito %s (%s)", usuario["login"], r["id"],
                     corpo.get("tipo") or "cadastro")
        return self._json({"ok": True, **r})

    def _mudar_avalista(self, usuario: dict, caminho: str, corpo: dict):
        """Os contratos de avalista (bi/avalista.py), para quem tem a página de crédito: conferir o que falta sem
        gravar, salvar (novo, ou por cima de um que existe: quem fez ou um administrador), excluir (idem) e gravar os
        dados da Mais Vida (só o administrador)."""
        if not self._pode_credito(usuario):
            return
        avalistas = self.app.avalistas
        if caminho == "/api/credito/avalista/conferir":
            return self._json(avalistas.conferir(corpo))
        if caminho == "/api/credito/avalista/fornecedor":
            r = avalistas.salvar_fornecedor(usuario, corpo.get("fornecedor"))
            log.info("%s salvou os dados da Mais Vida do contrato de avalista", usuario["login"])
            return self._json({"ok": True, **r})
        if caminho == "/api/credito/avalista/excluir":
            r = avalistas.excluir(usuario, corpo.get("id"))
            log.info("%s excluiu o contrato de avalista %s", usuario["login"], corpo.get("id"))
            return self._json({"ok": True, **r})
        r = avalistas.salvar(usuario, corpo, self._ids(usuario))
        if not r["ja_existia"]:
            log.info("%s %s o contrato de avalista %s (%s)", usuario["login"],
                     "editou" if corpo.get("id") not in (None, "") else "fez", r["id"], r["contrato"]["tipo"])
        return self._json({"ok": True, **r})

    def _pode_custo(self, usuario: dict) -> bool:
        if "custo_pessoal" in paginas_permitidas(usuario):
            return True
        self._erro("seu acesso não inclui a página Custo Pessoal", HTTPStatus.FORBIDDEN)
        return False

    def _corpo_arquivo(self, maximo: int) -> bytes:
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho > maximo:
            raise ValueError(f"o arquivo passou de {maximo // (1024 * 1024)} MB")
        return self.rfile.read(tamanho) if tamanho else b""

    def _mudar_custo(self, usuario: dict, caminho: str, q: dict):
        """Custo Pessoal (bi/custo_pessoal.py): enviar um extrato (o corpo é o PDF), excluir um, gravar o setor e o grupo
        das pessoas, importar o relatório de funcionários do Magis ou a planilha antiga (o corpo é o .xlsx) e baixar a
        competência em Excel."""
        if not self._pode_custo(usuario):
            return
        custo = self.app.custo_pessoal
        if caminho == "/api/rh/custo/extrato":
            r = custo.enviar(usuario, self._corpo_arquivo(MAX_PDF_EXTRATO))
            log.info("%s enviou o extrato da folha de %s (%s, %s pessoas)", usuario["login"], r["competencia"],
                     r["unidade"], r["pessoas"])
            return self._json({"ok": True, **r})
        if caminho == "/api/rh/custo/importar":  # tipo=setores (relatório do Magis) ou grupos (a planilha antiga)
            conteudo = self._corpo_arquivo(MAX_PLANILHA)
            if q.get("tipo") == "grupos":
                r = custo.importar_grupos(usuario, conteudo)
            elif q.get("tipo") == "setores":
                r = custo.importar_setores(usuario, conteudo)
            else:
                raise ValueError("tipo de planilha inválido")
            log.info("%s importou %s do custo pessoal (%s de %s)", usuario["login"], q.get("tipo"), r["gravados"],
                     r["lidos"])
            return self._json({"ok": True, **r})
        corpo = self._corpo_json()
        if caminho == "/api/rh/custo/extrato/excluir":
            custo.excluir(corpo.get("id"))
            log.info("%s excluiu o extrato %s do custo pessoal", usuario["login"], corpo.get("id"))
            return self._json({"ok": True})
        if caminho == "/api/rh/custo/troca":  # itens: [{cpf, campo, antes, novo}] (bi/gravacao_setor.py)
            try:
                r = self.app.trocas_setor.pedir(usuario, corpo.get("itens"))
            except PermissionError as e:
                return self._erro(str(e), HTTPStatus.FORBIDDEN)
            return self._json({"ok": True, **r})
        if caminho == "/api/rh/custo/config":  # quem pode gravar o setor no ERP (só o administrador: ROTAS_ADMIN)
            cfg = self.app.config_custo.salvar(corpo.get("config") or {}, usuario)
            log.info("%s salvou quem pode gravar o setor no ERP: %s", usuario["login"], cfg)
            return self._json({"ok": True, **self.app.trocas_setor.configuracao(self.app.usuarios.listar(), cfg)})
        if caminho == "/api/rh/custo/exportar":  # competencia e visao (setor ou grupo)
            visao = "grupo" if corpo.get("visao") == "grupo" else "setor"
            d = custo.tabela(corpo.get("competencia"))
            if not d.get("ativo"):
                raise ValueError(d.get("aviso"))
            conteudo = custo_pessoal_excel.documento(d, visao)
            nome = custo_pessoal_excel.nome_arquivo(d["competencia"], visao)
            log.info("%s baixou %s (%s KB)", usuario["login"], nome, len(conteudo) // 1024)
            return self._baixavel(conteudo, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", nome)
        return self._erro("rota desconhecida", HTTPStatus.NOT_FOUND)

    def _pode_manejo(self, usuario: dict) -> bool:
        if "manejo" in paginas_permitidas(usuario):
            return True
        self._erro("seu acesso não inclui a página Manejo da Base", HTTPStatus.FORBIDDEN)
        return False

    def _mudar_manejo(self, usuario: dict, caminho: str, corpo: dict):
        """Manejo da Base: a resposta de quem pode justificar ou o veredito do administrador, para um ou vários
        clientes. A resposta traz quantos foram gravados, os recusados (com o motivo) e a lista do mês como ficou."""
        if not self._pode_manejo(usuario):
            return
        ids = self._ids(usuario)  # os clientes dos vendedores do acesso (o administrador: todos)
        if caminho == "/api/manejo/veredito":  # só o administrador (ROTAS_ADMIN)
            r, oque = self.app.manejo.veredito(usuario, corpo), "deu o veredito"
        else:
            r, oque = self.app.manejo.justificar(usuario, ids, corpo), "justificou"
        if r["gravados"]:
            log.info("%s %s (%s) no Manejo da Base: %s cliente(s)%s", usuario["login"], oque, corpo.get("decisao"),
                     r["gravados"], f", {len(r['recusados'])} recusado(s)" if r["recusados"] else "")
        return self._json({"ok": True, **r, **self.app.manejo.listar(usuario, ids, corpo.get("mes"))})

    def _config_manejo(self) -> dict:
        """Manejo da Base › Configurar: as regras, os vendedores da campanha e, para "Quem justifica", os
        visualizadores com os vendedores do acesso de cada um já resolvidos (None = todos), para a tela avisar do
        vendedor da campanha que ficou sem ninguém para justificar."""
        v = self._visualizadores()
        acesso = {}
        if self.app.cache.pronto():
            for u in v["usuarios"]:
                ids = self._ids(u)
                acesso[u["login"]] = None if ids is None else sorted(ids)
        return {**self.app.manejo.config_dados(), "usuarios": v["usuarios"], "nomes": v["nomes"],
                "vendedores_do_acesso": acesso}

    def _salvar_config_manejo(self, eu: dict, corpo: dict):
        """Configuração da página Manejo da Base: as regras (config) e, em "usuarios", quem vê a página e quem pode
        justificar (os vendedores de cada pessoa ficam em Usuários). As duas partes vão numa transação só: ou grava
        tudo, ou nada. Sem config, as regras ficam como estão (não grava uma versão nova)."""
        config, acessos = corpo.get("config"), corpo.get("usuarios")
        regras = self.app.config_manejo
        if config:
            regras.validar(config)  # antes de abrir a transação
        versao = None
        with self.app.banco.conexao() as con:
            if acessos:
                self.app.usuarios.definir_manejo(acessos, con)
            if config:
                versao = regras.gravar(config, eu, con)
        if versao:
            regras.usar(*versao)
            log.info("%s salvou as regras do Manejo da Base (versão %s): %s", eu["login"], versao[0], versao[1])
            try:  # a campanha ligada ou uma regra trocada já vale para a lista (se falhar, vale na próxima leitura)
                self.app.manejo.sincronizar()
            except Exception:
                log.exception("manejo: falha ao atualizar a lista depois de salvar as regras")
        if acessos:
            log.info("%s alterou quem justifica no Manejo da Base: %s", eu["login"], ", ".join(acessos))
        return self._json({"ok": True, **self._config_manejo()})

    def _pode_assistente(self, usuario: dict) -> bool:
        if "assistente" in paginas_permitidas(usuario):
            return True
        self._erro("seu acesso não inclui o Assistente", HTTPStatus.FORBIDDEN)
        return False

    def _extras_do_assistente(self, usuario: dict) -> TabelasExtras:
        """As tabelas montadas na hora para quem pergunta (ou baixa um arquivo): as fórmulas do painel, só das páginas
        do acesso dela e, nas Premiações, só das abas e dos quadros de supervisor dela; as tabelas do banco do painel
        que ela pode ver; e as do cache que ficam fora do recorte (brindes, pedidos um a um, parcelas, comissão... a de
        comissão, só com os três quadros da aba Comissão)."""
        paginas, (abas, supervisores) = paginas_permitidas(usuario), premiacoes_permitidas(usuario)
        # As tabelas do banco do painel, cada uma com o corte da página de onde vem (bi/tabelas_painel.py).
        tabelas, negadas = self.app.tabelas_painel.extras(usuario, paginas, lambda: self._ids(usuario))
        # As tabelas do cache que não ficam no recorte (bi/tabelas_cache.py), com o mesmo corte das páginas.
        do_cache, negadas_cache = self.app.tabelas_cache.extras(usuario, paginas, abas, lambda: self._ids(usuario),
                                                                quadros_comissao_permitidos(usuario))
        return TabelasExtras({"formulas": (COLUNAS_FORMULAS,
                                           lambda: self.app.formulas.linhas(paginas, abas, supervisores)),
                              **tabelas, **do_cache}, {**negadas, **negadas_cache})

    def _perguntar(self, usuario: dict, corpo: dict):
        """Uma pergunta ao Assistente, {conversa, pergunta} (espera a resposta inteira: costuma levar de 10 s a
        1 min). O servidor lê a conversa do banco; sem conversa, começa uma nova."""
        if not self._pode_assistente(usuario):
            return
        vendedores, equipes = escopo_vendedores(usuario)
        tem_gestao = "gestao" in paginas_permitidas(usuario)
        gestao = self.app.gestao.contexto(usuario, (vendedores, equipes)) if tem_gestao else None
        agenda = self.app.agenda.contexto(usuario["id"]) if tem_gestao else None  # a agenda fica na Gestão
        sugestao = ((self.app.sugestao, vendedores, equipes) if "sugestao" in paginas_permitidas(usuario)
                    else None)
        try:
            return self._json(self.app.assistente.perguntar(usuario, corpo.get("conversa"), corpo.get("pergunta"),
                                                            vendedores, equipes, gestao,
                                                            "credito" in paginas_permitidas(usuario), agenda=agenda,
                                                            sugestao=sugestao,
                                                            extras=self._extras_do_assistente(usuario)))
        except ErroAssistente as e:
            log.warning("Assistente (%s): %s", usuario["login"], e)
            return self._erro(str(e), e.status)

    def _ler_historico(self, usuario: dict, caminho: str, q: dict):
        if not self._pode_assistente(usuario):
            return
        conversas, dono = self.app.conversas, usuario["id"]
        # A pergunta em andamento é lida antes da conversa: ela só sai daqui depois de a resposta estar gravada.
        pendente = self.app.assistente.pendente(dono)
        if caminho == "/api/assistente/conversas":
            return self._json({"conversas": conversas.listar(dono, q.get("busca")), "pendente": pendente})
        id_ = id_valido(q.get("id"))
        pendente = pendente if pendente and pendente["conversa"] == id_ else None
        conversa = conversas.obter(dono, id_) if id_ else None
        if conversa is None and pendente is None:
            raise NaoEncontrada("conversa não encontrada; ela pode ter sido excluída")
        rascunhos = [r for m in (conversa or {}).get("mensagens", []) for r in m.get("rascunhos") or []]
        if rascunhos and "gestao" in paginas_permitidas(usuario):  # os que já viraram campanha mostram o link
            lancadas = self.app.gestao.criadas_por_rascunho(usuario, [r["id"] for r in rascunhos])
            for r in rascunhos:
                r["acao"] = lancadas.get(r["id"])
        propostas = [p for m in (conversa or {}).get("mensagens", []) for p in m.get("agenda") or []]
        if propostas and "gestao" in paginas_permitidas(usuario):  # as que já foram aplicadas mostram o link
            aplicadas = self.app.agenda.aplicadas(usuario["id"], [p.get("id") for p in propostas])
            for p in propostas:
                p["aplicada"] = aplicadas.get(p.get("id"))
        return self._json({"conversa": conversa, "pendente": pendente})

    def _baixar_arquivo(self, usuario: dict, q: dict):
        """Um arquivo (Excel ou PDF) que o Assistente preparou numa conversa da pessoa, montado agora com o acesso de
        agora (só o dono da conversa encontra o arquivo)."""
        if not self._pode_assistente(usuario):
            return
        achado = self.app.conversas.arquivo(usuario["id"], q.get("id"))
        if achado is None:
            raise NaoEncontrada("arquivo não encontrado; a conversa pode ter sido excluída")
        arquivo, texto = achado
        vendedores, equipes = escopo_vendedores(usuario)
        try:
            conteudo, nome, tipo = self.app.assistente.arquivo(usuario, arquivo, texto, vendedores, equipes,
                                                               "credito" in paginas_permitidas(usuario),
                                                               extras=self._extras_do_assistente(usuario))
        except ErroAssistente as e:
            log.warning("arquivo do Assistente (%s): %s", usuario["login"], e)
            return self._erro(str(e), e.status)
        log.info("%s baixou %s (%s KB)", usuario["login"], nome, len(conteudo) // 1024)
        return self._baixavel(conteudo, tipo, nome)

    def _mudar_historico(self, usuario: dict, caminho: str, corpo: dict):
        if not self._pode_assistente(usuario):
            return
        conversas, dono = self.app.conversas, usuario["id"]
        if caminho == "/api/assistente/conversa/renomear":
            return self._json({"ok": True, "conversa": conversas.renomear(dono, corpo.get("id"), corpo.get("titulo"))})
        pendente = self.app.assistente.pendente(dono)
        if pendente and pendente["conversa"] == id_valido(corpo.get("id")):
            raise ValueError("espere a resposta antes de excluir esta conversa")
        conversas.excluir(dono, corpo.get("id"))
        return self._json({"ok": True})

    def _salvar_config_metas(self, eu: dict, corpo: dict):
        """Configuração da página Metas: as regras de cálculo e, em "usuarios", as abas que cada visualizador vê (os
        vendedores dele ficam em Usuários). As duas partes vão numa transação só: ou grava tudo, ou nada."""
        acessos = corpo.pop("usuarios", None)
        configuracao = self.app.configuracao
        if corpo:
            configuracao.validar(corpo)  # antes de abrir a transação
        versao = None
        with self.app.banco.conexao() as con:
            if acessos:
                self.app.usuarios.definir_metas(acessos, con)
            if corpo:
                versao = configuracao.gravar(corpo, eu, con)
        if versao:
            configuracao.usar(*versao)
            log.info("%s salvou as regras de Metas (versão %s)", eu["login"], versao[0])
        if acessos:
            log.info("%s alterou as abas de Metas de %s", eu["login"], ", ".join(acessos))
        return self._json({"ok": True, "config": configuracao.atual(), **self._visualizadores()})

    def _acesso_premiacoes(self) -> dict:
        """Para Premiações › Configurar › Acesso por usuário: os visualizadores (com as páginas, os vendedores do acesso e
        as abas e os supervisores das Premiações de cada um) e o nome dos vendedores das listas de "só alguns"."""
        v = self._visualizadores()
        return {"usuarios": v["usuarios"], "nomes": v["nomes"]}

    def _salvar_config_premiacoes(self, eu: dict, corpo: dict):
        """Configuração da página Premiações: as regras (config) e, em "usuarios", as abas e os supervisores que cada
        visualizador vê (os vendedores dele ficam em Usuários). As duas partes vão numa transação só: ou grava tudo, ou
        nada. Sem config, as regras ficam como estão (não grava uma versão nova)."""
        config, acessos = corpo.get("config"), corpo.get("usuarios")
        regras = self.app.config_premiacoes
        if config:
            regras.validar(config)  # antes de abrir a transação
        versao = None
        with self.app.banco.conexao() as con:
            if acessos:
                self.app.usuarios.definir_premiacoes(acessos, con)
            if config:
                versao = regras.gravar(config, eu, con)
        if versao:
            regras.usar(*versao)
            log.info("%s salvou as regras das Premiações (versão %s)", eu["login"], versao[0])
        if acessos:
            log.info("%s alterou o acesso de %s às Premiações", eu["login"], ", ".join(acessos))
        return self._json({"ok": True, **self.app.premiacoes.config_dados(corpo.get("mes")),
                           **self._acesso_premiacoes()})

    def _salvar_config_projecoes(self, eu: dict, corpo: dict):
        """Configuração da página Projeções: os vendedores da página (os de cada pessoa ficam em Usuários)."""
        config = self.app.config_projecoes
        with self.app.banco.conexao() as con:
            versao = config.gravar(corpo.get("vendedores") or {}, eu, con)
        config.usar(*versao)
        log.info("%s salvou a configuração das projeções (versão %s)", eu["login"], versao[0])
        return self._json({"ok": True, **self._config_projecoes()})

    def _receber(self):
        """VPS: pacote com o cache e as planilhas, assinado pelo coletor ou pelo computador da empresa (sem login)."""
        if not self.app.recebimento:
            return self._erro("rota desconhecida", HTTPStatus.NOT_FOUND)
        tamanho = int(self.headers.get("Content-Length") or 0)
        try:
            r = self.app.recebimento.receber(self.rfile, tamanho, self.headers.get("X-BI-Data"),
                                             self.headers.get("X-BI-Assinatura"))
        except Recusado as e:
            log.warning("pacote recusado de %s: %s", self._ip(), e)
            return self._erro(str(e), HTTPStatus.FORBIDDEN)
        self.app.depois_de_receber(tamanho)  # o cache já foi trocado: o que depende dos dados novos roda à parte
        return self._json(r)

    def _sinal(self):
        """VPS: o sinal do coletor (bi/sincronizacao.py), assinado com a chave do envio dos dados (sem login). A
        resposta diz se há um pedido de "Sincronizar agora" esperando."""
        if not self.app.recebimento:
            return self._erro("rota desconhecida", HTTPStatus.NOT_FOUND)
        tamanho = int(self.headers.get("Content-Length") or 0)
        if not 0 < tamanho <= MAX_SINAL:
            return self._erro("sinal vazio ou grande demais")
        corpo = self.rfile.read(tamanho)
        try:
            conferir_assinatura(self.app.recebimento.chave, self.headers.get("X-BI-Data"),
                                self.headers.get("X-BI-Assinatura"), hashlib.sha256(corpo).hexdigest())
        except Recusado as e:
            log.warning("sinal recusado de %s: %s", self._ip(), e)
            return self._erro(str(e), HTTPStatus.FORBIDDEN)
        return self._json(self.app.sincronizacao.sinal(json.loads(corpo)))

    def _pagina(self, caminho: str):
        """index.html para quem está conectado, login.html para os outros. Com o banco fora do ar, a tela de login
        abre e mostra o aviso que /api/sessao devolve."""
        try:
            usuario = self._usuario()
        except BancoForaDoAr:
            usuario = None
        if caminho in ("/login", "/login.html"):
            return self._redireciona("/") if usuario else self._arquivo(WEB / "login.html")
        return self._arquivo(WEB / "index.html") if usuario else self._redireciona("/login")

    def _ler_agenda(self, usuario: dict, caminho: str, q: dict):
        if not self._pode_gestao(usuario):
            return
        eu = usuario["id"]
        if caminho == "/api/agenda":  # mes=2026-10 (vazio = o mês de hoje): as atividades, as tarefas e o Google
            m = self.app.tarefas.no_mes(eu, self.app.agenda.mes(eu, q.get("mes")))
            return self._json(self.app.google.no_mes(eu, m))
        if caminho == "/api/agenda/google":  # as contas Google conectadas e as agendas delas (sem a autorização)
            return self._json(self.app.google.listar(eu))
        if caminho == "/api/agenda/pessoas":  # quem pode participar de uma tarefa
            return self._json(self.app.tarefas.pessoas(eu))
        if caminho == "/api/agenda/tarefa":  # id=…: a tarefa aberta, com as subtarefas de todos
            return self._json(self.app.tarefas.obter(eu, q.get("id")))
        if caminho == "/api/agenda/quadro":  # o kanban: as tarefas pelo vencimento e as concluídas
            return self._json(self.app.tarefas.quadro(eu))
        return self._json(self.app.agenda.historico(eu, q.get("id")))

    def _avisos(self, usuario: dict, caminho: str):
        """O que o painel de quem tem a Gestão confere a cada minuto (web/js/avisos.js): os avisos de prazo que
        faltam gerar, as tarefas e subtarefas vencidas que a pessoa precisa justificar agora (o painel fica
        bloqueado até ela justificar) e quantas notificações ela não leu. /api/notificacoes: a lista do sino."""
        if not self._pode_gestao(usuario):
            return
        eu = usuario["id"]
        if caminho == "/api/notificacoes":
            return self._json(self.app.notificacoes.listar(eu))
        self.app.tarefas.gerar_avisos(eu)
        return self._json({"pendencias": self.app.tarefas.pendencias(eu),
                           "nao_lidas": self.app.notificacoes.contar(eu)})

    def _mudar_notificacoes(self, usuario: dict, caminho: str, corpo: dict):
        """As notificações que a pessoa abriu no sino (lidas) ou tirou dele (excluir): ids, ou todas; a resposta traz
        quantas faltam ler."""
        if not self._pode_gestao(usuario):
            return
        fazer = (self.app.notificacoes.excluir if caminho == "/api/notificacoes/excluir"
                 else self.app.notificacoes.marcar_lidas)
        n = fazer(usuario["id"], corpo.get("ids"), bool(corpo.get("todas")))
        return self._json({"ok": True, "nao_lidas": n})

    def _mudar_agenda(self, usuario: dict, caminho: str, corpo: dict):
        if not self._pode_gestao(usuario):
            return
        if caminho.startswith(("/api/agenda/tarefa", "/api/agenda/subtarefa")):
            return self._mudar_tarefa(usuario, caminho, corpo)
        if caminho.startswith("/api/agenda/google"):
            return self._mudar_google(usuario, caminho, corpo)
        agenda, eu, id_ = self.app.agenda, usuario["id"], corpo.get("id")
        if caminho == "/api/agenda/atividades":  # avisos: o Google da pessoa ocupado no horário (gravou assim mesmo)
            a = agenda.criar(eu, corpo.get("atividade") or {})
            log.info("%s criou a atividade %s na agenda", usuario["login"], a["id"])
            return self._json({"ok": True, "atividade": a, "avisos": a.pop("avisos")})
        if caminho == "/api/agenda/atividade/editar":
            a = agenda.editar(eu, id_, corpo.get("atividade") or {})
            return self._json({"ok": True, "atividade": a, "avisos": a.pop("avisos")})
        if caminho == "/api/agenda/atividade/encerrar":
            return self._json({"ok": True, **agenda.encerrar(eu, id_)})
        if caminho == "/api/agenda/atividade/excluir":
            agenda.excluir(eu, id_)
            log.info("%s excluiu a atividade %s da agenda", usuario["login"], id_)
            return self._json({"ok": True})
        if caminho == "/api/agenda/concluir":
            # pessoa: o dia de outra pessoa que faz a atividade (só quem criou marca); sem ela, o de quem pede
            return self._json({"ok": True, "item": agenda.concluir(eu, id_, corpo.get("dia"), corpo.get("feedback"),
                                                                    corpo.get("pessoa"))})
        if caminho == "/api/agenda/proposta":  # o botão de uma proposta do Assistente (criar, editar, concluir…)
            proposta = self.app.conversas.proposta_agenda(eu, id_)
            if proposta is None:
                raise NaoEncontrada("proposta não encontrada; a conversa pode ter sido excluída")
            r = agenda.aplicar(eu, proposta)
            if not r["ja_aplicada"]:
                log.info("%s aplicou na agenda uma proposta do Assistente (%s, atividade %s)", usuario["login"],
                         r["acao"], r["atividade"])
            return self._json({"ok": True, **r})
        agenda.desfazer(eu, id_, corpo.get("dia"), corpo.get("pessoa"))  # /api/agenda/desfazer
        return self._json({"ok": True})

    def _mudar_tarefa(self, usuario: dict, caminho: str, corpo: dict):
        """Tarefas e subtarefas da agenda; a resposta traz a tarefa como ficou (menos ao excluir)."""
        tarefas, eu, id_ = self.app.tarefas, usuario["id"], corpo.get("id")
        if caminho == "/api/agenda/tarefas":
            t = tarefas.criar(eu, corpo.get("tarefa") or {})
            log.info("%s criou a tarefa %s na agenda", usuario["login"], t["id"])
        elif caminho == "/api/agenda/tarefa/editar":
            t = tarefas.editar(eu, id_, corpo.get("tarefa") or {}, corpo.get("versao"))
        elif caminho == "/api/agenda/tarefa/excluir":
            tarefas.excluir(eu, id_)
            log.info("%s excluiu a tarefa %s da agenda", usuario["login"], id_)
            return self._json({"ok": True})
        elif caminho == "/api/agenda/tarefa/concluir":
            t = tarefas.concluir(eu, id_)
        elif caminho == "/api/agenda/tarefa/desfazer":
            t = tarefas.desfazer(eu, id_)
        elif caminho == "/api/agenda/tarefa/mover":  # situacao: a_fazer, fazendo ou concluida (na janela da tarefa)
            t = tarefas.mover(eu, id_, corpo.get("situacao"))
        elif caminho == "/api/agenda/tarefa/justificar":  # justificativa: o porquê do atraso; concluir: e conclui
            t = tarefas.justificar(eu, id_, corpo.get("justificativa"), bool(corpo.get("concluir")))
        elif caminho == "/api/agenda/subtarefas":  # id: a tarefa
            t = tarefas.nova_subtarefa(eu, id_, corpo.get("subtarefa") or {})
        elif caminho == "/api/agenda/subtarefa/editar":
            t = tarefas.editar_subtarefa(eu, id_, corpo.get("subtarefa") or {})
        elif caminho == "/api/agenda/subtarefa/concluir":
            t = tarefas.concluir_subtarefa(eu, id_)
        elif caminho == "/api/agenda/subtarefa/mover":
            t = tarefas.mover_subtarefa(eu, id_, corpo.get("situacao"))
        elif caminho == "/api/agenda/subtarefa/justificar":
            t = tarefas.justificar_subtarefa(eu, id_, corpo.get("justificativa"), bool(corpo.get("concluir")))
        else:  # /api/agenda/subtarefa/desfazer
            t = tarefas.desfazer_subtarefa(eu, id_)
        # avisos: o Google de quem grava ocupado num horário da tarefa (gravou assim mesmo)
        return self._json({"ok": True, "tarefa": t, "avisos": t.pop("avisos", [])})

    def _mudar_google(self, usuario: dict, caminho: str, corpo: dict):
        """As contas Google da pessoa (bi/google_agenda.py): ligar ou desligar uma agenda, desconectar a conta e reler
        agora. A resposta traz a lista como ficou; a autorização não vai para o log nem volta na resposta."""
        google, eu = self.app.google, usuario["id"]
        if caminho == "/api/agenda/google/ligar":  # id: a agenda; ligada: true (aparece no BI) ou false
            google.ligar(eu, corpo.get("id"), bool(corpo.get("ligada")))
        elif caminho == "/api/agenda/google/desconectar":  # id: a conta
            google.desconectar(eu, corpo.get("id"))
            log.info("%s desconectou a conta Google %s", usuario["login"], corpo.get("id"))
        else:  # /api/agenda/google/atualizar (id: a conta; vazio: todas as da pessoa)
            google.atualizar(eu, corpo.get("id"))
        return self._json({"ok": True, **google.listar(eu)})

    def _login_google(self, caminho: str, q: dict):
        """O login com o Google, numa janelinha: entrar manda para o Google (com o state desta pessoa); retorno é a
        volta de lá, com o código, e só vale na mesma sessão do BI que começou. O resultado vai para web/google.html no
        fragmento (#ok=… ou #erro=…), que não chega aos logs; o código e a autorização nunca vão para o log."""
        try:
            usuario = self._usuario()
            if usuario is None:
                raise ValueError("faça login no BI e tente de novo")
            if "gestao" not in paginas_permitidas(usuario):
                raise ValueError("seu acesso não inclui a página Gestão")
            if caminho == "/api/agenda/google/entrar":
                return self._redireciona(self.app.google.endereco_login(usuario["id"]))
            r = self.app.google.retorno(usuario["id"], q)
            log.info("%s %s a conta Google %s", usuario["login"], "conectou" if r["nova"] else "reconectou", r["id"])
            return self._redireciona("/google.html#" + urlencode({"ok": r["email"]}))
        except CONEXAO_PERDIDA:
            return
        except (ValueError, NaoEncontrada) as e:
            return self._redireciona("/google.html#" + urlencode({"erro": str(e)}))
        except BancoForaDoAr as e:
            log.warning("banco de dados fora do ar no login com o Google: %s", e)
            return self._redireciona("/google.html#" + urlencode({"erro": e.aviso}))
        except Exception:
            log.error("erro no login com o Google (%s)\n%s", caminho, traceback.format_exc())
            return self._redireciona("/google.html#" + urlencode({"erro": "erro interno no login com o Google; tente "
                                                                          "de novo"}))

    # --- API pública (docs/api_publica.md) -------------------------------------------------
    def _api(self, metodo: str, url):
        """As rotas /api/v1: só leitura da Gestão, para o servidor de outro aplicativo, com a chave da pessoa. Vem antes
        do cookie e da conferência de origem (a API não usa cookie) e tem o próprio tratamento de erros: o erro
        interno não leva o texto da exceção para fora."""
        try:
            # O corpo do POST é lido antes de qualquer resposta (e antes da vaga: quem manda devagar não segura a API).
            # Fechar a conexão com dados por ler faz o sistema mandar um "reset", e o cliente pode perder a resposta.
            bruto = self._corpo_api() if metodo == "POST" else b""
            if not self.app.api_ativa:
                return self._erro("a API pública está desligada neste servidor", HTTPStatus.SERVICE_UNAVAILABLE)
            if self.headers.get("Origin"):  # navegador: a chave não pode ficar numa página
                return self._erro("a API pública é só para servidores; o navegador não pode chamá-la",
                                  HTTPStatus.FORBIDDEN)
            esperado = ROTAS_API.get(url.path)
            if esperado is None:
                return self._erro("rota desconhecida", HTTPStatus.NOT_FOUND)
            if metodo != esperado:
                return self._erro(f"use {esperado} neste endereço", HTTPStatus.METHOD_NOT_ALLOWED, {"Allow": esperado})
            if url.path == "/api/v1/entrar":
                corpo = self._corpo_entrar(bruto)
                with self.app.limite_api.vaga():
                    return self._api_entrar(corpo)
            # keep_blank_values: abrir= (vazio) quer dizer "sem abertura"; sem o parâmetro, a abertura padrão
            q = {k: v[-1] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
            with self.app.limite_api.vaga():
                return self._api_com_chave(url.path, q)
        except CONEXAO_PERDIDA:
            return
        except ApiOcupada:
            log.warning("API pública: todas as vagas ocupadas; pedido de %s recusado (%s)", self._ip(), url.path)
            return self._erro("muitos pedidos ao mesmo tempo; tente de novo em alguns segundos",
                              HTTPStatus.SERVICE_UNAVAILABLE, {"Retry-After": "5"})
        except BancoForaDoAr as e:
            return self._banco_fora_do_ar(e)
        except NaoEncontrada as e:
            return self._erro(str(e), HTTPStatus.NOT_FOUND)
        except PermissionError as e:  # sem a página Gestão; região fora do acesso
            return self._erro(str(e), HTTPStatus.FORBIDDEN)
        except RuntimeError as e:  # os dados de vendas ainda sendo preparados
            return self._erro(str(e), HTTPStatus.SERVICE_UNAVAILABLE, {"Retry-After": "60"})
        except ValueError as e:
            return self._erro(str(e))
        except KeyError as e:
            return self._erro(f"parâmetro inválido: {e}")
        except Exception:
            log.error("erro na API pública em %s\n%s", url.path, traceback.format_exc())
            return self._erro("erro interno; tente de novo mais tarde", HTTPStatus.INTERNAL_SERVER_ERROR)

    def _corpo_api(self) -> bytes:
        """O corpo de um POST da API, inteiro: até 16 KB, com Content-Length (sem Transfer-Encoding)."""
        if self.headers.get("Transfer-Encoding"):
            raise ValueError("mande o corpo com Content-Length, sem Transfer-Encoding")
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ValueError("Content-Length inválido") from None
        if not 0 <= tamanho <= MAX_CORPO_ENTRAR:
            raise ValueError(f"o corpo do pedido passa de {MAX_CORPO_ENTRAR} bytes")
        if not tamanho:
            return b""
        self.connection.settimeout(ESPERA_CORPO)
        try:
            bruto = self.rfile.read(tamanho)
        except TimeoutError:
            raise ValueError("o corpo do pedido não chegou inteiro") from None
        if len(bruto) < tamanho:
            raise ValueError("o corpo do pedido não chegou inteiro")
        return bruto

    def _corpo_entrar(self, bruto: bytes) -> dict:
        """O corpo do /api/v1/entrar, conferido antes de contar qualquer tentativa (um pedido mal formado não é senha
        errada): JSON (Content-Type: application/json), um objeto com login, senha e aplicativo em texto."""
        tipo = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if tipo != "application/json":
            raise ValueError("mande o corpo em JSON, com Content-Type: application/json")
        try:
            corpo = json.loads(bruto or b"null")
        except ValueError:  # JSON quebrado ou texto que não é UTF-8
            raise ValueError("o corpo não é um JSON válido") from None
        if not isinstance(corpo, dict) or not all(isinstance(corpo.get(c), str) for c in ("login", "senha", "aplicativo")):
            raise ValueError("mande login, senha e aplicativo, em texto")
        return corpo

    def _api_entrar(self, corpo: dict):
        """O login do outro aplicativo: a chave da pessoa nesse aplicativo. Conta no mesmo limite de senhas erradas do
        site (por login e por endereço); a senha e a chave nunca vão para o log."""
        login, ip = corpo["login"].strip().lower(), self._ip()
        espera = self.app.tentativas.espera(login, ip)
        if espera:
            return self._erro(f"muitas tentativas erradas; tente de novo em {math.ceil(espera / 60)} min",
                              HTTPStatus.TOO_MANY_REQUESTS, {"Retry-After": str(espera)})
        try:
            r = self.app.usuarios.criar_chave(login, corpo["senha"], corpo["aplicativo"], self.app.validade_chave)
        except PermissionError:
            self.app.tentativas.acertou(login)  # a senha estava certa
            log.warning("login pela API de %s recusado: sem a página Gestão (%s)", login, ip)
            raise
        if r is None:
            self.app.tentativas.falhou(login, ip)
            log.warning("login pela API recusado para %r (%s)", login, ip)
            return self._erro("usuário ou senha incorretos", HTTPStatus.UNAUTHORIZED)
        self.app.tentativas.acertou(login)
        log.info("%s entrou pela API pelo aplicativo %r (chave %s, %s)", login, r["aplicativo"], r["id"], ip)
        return self._json({"chave": r["chave"], "expira_em": r["expira_em"], "usuario": r["usuario"]})

    def _chave_do_pedido(self) -> str | None:
        """A chave do cabeçalho Authorization: Bearer. Nunca do endereço, que vai parar nos logs."""
        tipo, _, chave = (self.headers.get("Authorization") or "").strip().partition(" ")
        if tipo.lower() != "bearer":
            return None
        return chave.strip() or None

    def _api_com_chave(self, caminho: str, q: dict):
        """As rotas da API que usam a chave: a pessoa é relida a cada pedido (acesso, papel, vendedores), como o cookie."""
        chave = self._chave_do_pedido()
        achada = self.app.usuarios.da_chave(chave) if chave else None
        if achada is None:
            if chave:
                log.warning("API pública: chave recusada (%s)", self._ip())
            return self._erro("chave ausente, vencida ou desconectada; entre de novo pelo /api/v1/entrar",
                              HTTPStatus.UNAUTHORIZED,
                              {"WWW-Authenticate": 'Bearer realm="bi"' + (', error="invalid_token"' if chave else "")})
        usuario, info = achada
        if caminho == "/api/v1/sair":  # fora do limite por minuto: sair sempre funciona
            self.app.usuarios.revogar_chave(usuario["id"], info["id"])
            log.info("%s saiu pela API do aplicativo %r (chave %s)", usuario["login"], info["aplicativo"], info["id"])
            return self._json({"ok": True})
        espera = self.app.limite_api.espera(info["id"])
        if espera:
            return self._erro(f"muitos pedidos com esta chave; espere {espera} s", HTTPStatus.TOO_MANY_REQUESTS,
                              {"Retry-After": str(espera)})
        tem_gestao = "gestao" in paginas_permitidas(usuario)
        if caminho == "/api/v1/eu":
            return self._json({"usuario": {k: usuario[k] for k in ("id", "login", "nome", "papel")},
                               "gestao": tem_gestao,
                               "chave": {k: info[k] for k in ("aplicativo", "criada_em", "expira_em")}})
        if not tem_gestao:
            return self._erro("seu acesso não inclui a página Gestão", HTTPStatus.FORBIDDEN)
        gestao, escopo = self.app.gestao, escopo_vendedores(usuario)
        if caminho == "/api/v1/gestao/quadro":
            dados = gestao.quadro(usuario, escopo, q.get("regiao"))
        elif caminho == "/api/v1/gestao/vendedor":
            dados = gestao.historico(usuario, escopo, q.get("id"))
        else:  # o mesmo detalhe da tela, só do tipo do endereço
            tipo = "acao" if caminho == "/api/v1/gestao/campanha" else "objetivo"
            dados = gestao.detalhe(usuario, escopo, q.get("id"), q.get("abrir", "padrao"), tipo)
        dados.pop("pode_editar", None)  # a API não edita
        return self._json(dados)

    # --- rotas ---------------------------------------------------------------------------
    def do_GET(self):
        url = urlparse(self.path)
        if url.path.startswith(PREFIXO_API):
            return self._api("GET", url)
        q = {k: v[-1] for k, v in parse_qs(url.query).items()}
        try:
            if not url.path.startswith("/api/") and url.path not in PAGINAS_HTML:
                return self._arquivo(WEB / url.path.lstrip("/"))  # CSS, JS e imagens: sem dados nem banco
            if url.path in PAGINAS_HTML:
                return self._pagina(url.path)
            if url.path in ROTAS_GOOGLE_LOGIN:
                return self._login_google(url.path, q)
            usuario = self._usuario()
            if url.path == "/api/sessao":
                return self._json(self._sessao(usuario))
            if not self._autorizado(usuario, url.path):
                return
            if url.path == "/api/estado":
                return self._json(self.app.estado())
            if url.path == "/api/opcoes":
                opcoes = self.app.calc.opcoes()
                permitidas = self._visoes_do_acesso(usuario)
                opcoes["visoes"] = [v for v in opcoes["visoes"] if v["id"] in permitidas]
                return self._json(opcoes)
            lista = lambda k: [int(x) for x in q[k].split(",") if x.strip()] if q.get(k) else None  # noqa: E731
            meses_q = lambda: [tuple(int(p) for p in m.split("-"))  # noqa: E731
                               for m in (q.get("meses") or "").split(",") if m.strip()]
            if url.path == "/api/visao":
                if "metas" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página de Metas", HTTPStatus.FORBIDDEN)
                visao = q.get("visao", "es")
                if visao not in self._visoes_do_acesso(usuario):
                    return self._erro("seu acesso não inclui esta visão", HTTPStatus.FORBIDDEN)
                # meses=2026-09,2026-10 (vários meses somados); vendedores=12,15 (vazio = todos do acesso)
                return self._json(self.app.calc.visao(visao, meses_q(), lista("vendedores"), self._ids(usuario)))
            if url.path == "/api/metas/clientes":
                # As janelas dos cards das abas Metas ES, BA e Edir: lista=nao_atendidos ou mix, com os filtros da página.
                if "metas" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página de Metas", HTTPStatus.FORBIDDEN)
                visao = q.get("visao", "es")
                if visao not in self._visoes_do_acesso(usuario):
                    return self._erro("seu acesso não inclui esta visão", HTTPStatus.FORBIDDEN)
                listas = {"nao_atendidos": self.app.metas_clientes.nao_atendidos,
                          "mix": self.app.metas_clientes.fora_do_mix}
                if q.get("lista") not in listas:
                    return self._erro("lista desconhecida")
                return self._json(listas[q["lista"]](visao, meses_q(), lista("vendedores"), self._ids(usuario)))
            if url.path == "/api/projecoes":
                if "projecoes" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página de Projeções", HTTPStatus.FORBIDDEN)
                permitidos, equipes = escopo_vendedores(usuario)
                try:
                    return self._json(self.app.projetor.calcular(lista("vendedores"), lista("produtos"),
                                                                 permitidos, equipes))
                except SemVendedores as e:
                    return self._erro(str(e), HTTPStatus.FORBIDDEN)
            if url.path == "/api/sugestao":
                if "sugestao" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página Sugestão de Metas", HTTPStatus.FORBIDDEN)
                # estado=BA&mes=2026-11 (o mês da meta; o base é o anterior)&vendedores=98,113&area=170 (vazios =
                # todos; vendedor=98, o nome antigo, ainda vale)
                return self._json(self.app.sugestao.calcular(q.get("estado"), q.get("mes"),
                                                             q.get("vendedores") or q.get("vendedor"),
                                                             q.get("area"), *escopo_vendedores(usuario),
                                                             admin=eh_admin(usuario)))
            if url.path == "/api/sugestao/config":
                return self._json(self.app.sugestao.config_dados(q.get("mes")))
            if url.path == "/api/sugestao/aprovacao":  # estado=BA&mes=2026-11
                return self._json(self.app.sugestao.aprovacao(q.get("estado"), q.get("mes")))
            if url.path in ("/api/premiacoes", "/api/premiacoes/pdf", "/api/premiacoes/excel"):
                if "premiacoes" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página Premiações", HTTPStatus.FORBIDDEN)
                # aba=vendedores|supervisores|comissao (vazio = a primeira do acesso)&mes=2026-10 (vazio = o mês dos
                # dados). As abas, os supervisores e os quadros da Comissão da pessoa vêm da configuração da página; os
                # vendedores, de Usuários. Na Comissão, os filtros vendedor=124,141 e rota=166,sem (um ou vários de cada;
                # a rota é a área do cliente, "sem" = sem área), também no PDF e no Excel.
                acesso = (q.get("aba"), q.get("mes"), *escopo_vendedores(usuario), *premiacoes_permitidas(usuario))
                filtros = {"vendedor": q.get("vendedor"), "rota": q.get("rota"),
                           "quadros": quadros_comissao_permitidos(usuario)}
                if url.path == "/api/premiacoes/pdf":  # a tabela da aba em PDF, montada agora com o acesso de quem baixa
                    conteudo, nome = self.app.premiacoes.pdf(*acesso, **filtros)
                    log.info("%s baixou %s (%s KB)", usuario["login"], nome, len(conteudo) // 1024)
                    return self._baixavel(conteudo, TIPO_PDF, nome)
                if url.path == "/api/premiacoes/excel":  # a aba Comissão em Excel, também com o acesso de quem baixa
                    conteudo, nome = self.app.premiacoes.excel(*acesso, **filtros)
                    log.info("%s baixou %s (%s KB)", usuario["login"], nome, len(conteudo) // 1024)
                    return self._baixavel(conteudo, TIPOS_ARQUIVO[EXCEL][1], nome)
                return self._json(self.app.premiacoes.calcular(*acesso, **filtros))
            if url.path == "/api/premiacoes/config":
                return self._json({**self.app.premiacoes.config_dados(q.get("mes")), **self._acesso_premiacoes()})
            if url.path in ("/api/devolucoes", "/api/devolucoes/parecer"):
                if "devolucoes" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página Devoluções", HTTPStatus.FORBIDDEN)
                permitidos, equipes = escopo_vendedores(usuario)
                if url.path == "/api/devolucoes/parecer":
                    # tipo=vendedor|regiao|geral|todos&mes=2026-09&vendedor=98&regiao=BA: o Parecer em PDF (todos = zip)
                    conteudo, nome, tipo = self.app.devolucoes.arquivo(q.get("mes"), q.get("tipo"), q.get("vendedor"),
                                                                       q.get("regiao"), permitidos, equipes)
                    log.info("%s baixou %s (%s KB)", usuario["login"], nome, len(conteudo) // 1024)
                    return self._baixavel(conteudo, tipo, nome)
                # aba=resumo|entrega|cliente|vendedores&mes=2026-10&regiao=BA|ES|TERC&vendedores=98,141 (vazios = o
                # Resumo, o mês dos dados, todas as regiões e todos os vendedores)
                return self._json(self.app.devolucoes.calcular(q.get("aba"), q.get("mes"), q.get("regiao"),
                                                               lista("vendedores"), permitidos, equipes))
            if url.path == "/api/sincronizacao":
                if "sincronizacao" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página Sincronização", HTTPStatus.FORBIDDEN)
                return self._json(self.app.sincronizacao.situacao(usuario))
            if url.path == "/api/rh/custo":  # competencia=AAAA-MM (vazia = a mais recente)
                if self._pode_custo(usuario):
                    d = self.app.custo_pessoal.tabela(q.get("competencia"))
                    if d.get("ativo"):
                        d["troca"] = self.app.trocas_setor.para_a_pagina(usuario)
                    return self._json(d)
                return
            if url.path == "/api/rh/custo/config":  # quem pode gravar o setor no ERP (só o administrador)
                return self._json(self.app.trocas_setor.configuracao(self.app.usuarios.listar()))
            if url.path == "/api/inadimplencia":
                if "inadimplencia" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página Inadimplência", HTTPStatus.FORBIDDEN)
                permitidos, equipes = escopo_vendedores(usuario)
                # aba=geral|cobranca|vendedores|pagamento&regiao=BA|ES|TERC&supervisor=3&vendedores=98,141 (vazios = a
                # Visão geral, todas as regiões, todos os supervisores e todos os vendedores do acesso)
                return self._json(self.app.inadimplencia.calcular(q.get("aba"), q.get("regiao"), q.get("supervisor"),
                                                                  lista("vendedores"), permitidos, equipes))
            if url.path in ("/api/credito", "/api/credito/busca", "/api/credito/analise", "/api/credito/reanalises",
                            "/api/credito/serasa", "/api/credito/rentabilidade"):
                if not self._pode_credito(usuario):
                    return
                # Os vendedores do acesso: a busca só acha os clientes deles, os títulos são só deles, e cliente de
                # fora dá 403 (o limite, o em aberto e o parecer continuam do cliente inteiro).
                ids = self._ids(usuario)
                if url.path == "/api/credito/busca":  # texto=: nome, razão social ou CNPJ; cliente=12: o desse código
                    if q.get("cliente"):
                        return self._json({"clientes": self.app.credito.cliente_da_busca(q.get("cliente"), permitidos=ids)})
                    return self._json({"clientes": self.app.credito.buscar(q.get("texto", ""), permitidos=ids)})
                if url.path == "/api/credito/analise":  # cliente=12&limite=80000: o parecer de um limite total novo
                    return self._json(self.app.credito.analisar(q.get("cliente"), q.get("limite"), permitidos=ids))
                if url.path == "/api/credito/reanalises":  # cliente=12: as reanálises registradas e o que o form usa
                    self.app.credito.conferir_cliente(q.get("cliente"), ids)
                    return self._json(self.app.reanalises.listar(q.get("cliente"), usuario))
                if url.path == "/api/credito/serasa":  # cliente=12: o último envio do Serasa e os anteriores
                    self.app.credito.conferir_cliente(q.get("cliente"), ids)
                    return self._json(self.app.serasa.listar(q.get("cliente"), usuario))
                if url.path == "/api/credito/rentabilidade":  # clientes=12,15: o lucro bruto com as contas do CRM
                    clientes = lista("clientes") or []
                    for c in clientes:
                        self.app.credito.conferir_cliente(c, ids)
                    return self._json(self.app.crm.rentabilidade(clientes))
                # clientes=12,15 (os limites somam); ordem=valor,cliente&sentido=desc,asc ordena a tabela de títulos
                # (a primeira coluna manda, as outras desempatam)
                inteiro = lambda k: int(q[k]) if q.get(k, "").strip() else None  # noqa: E731
                d = self.app.credito.calcular(lista("clientes"), inteiro("mes"), inteiro("ano"), inteiro("vendedor"),
                                              permitidos=ids, ordem=q.get("ordem") or None,
                                              sentido=q.get("sentido") or None)
                try:  # as regras do crédito, para o "como calcula": a página abre mesmo com o banco fora do ar
                    d["regras"] = self.app.config_credito.atual()
                except BancoForaDoAr:
                    d["regras"] = None
                return self._json(d)
            if url.path == "/api/credito/config":  # as regras do crédito (só o administrador)
                return self._json(self._config_credito())
            if url.path == "/api/credito/capas":  # as capas de análise de crédito e o que o formulário usa
                if not self._pode_credito(usuario):
                    return
                # busca=texto: o nome do cliente, a razão social, o CNPJ ou o código; id=12: só essa capa
                return self._json(self.app.capas.listar(usuario, self._ids(usuario), q.get("busca"), q.get("id")))
            if url.path in ("/api/credito/avalistas", "/api/credito/avalista/cliente", "/api/credito/avalista/pdf"):
                if not self._pode_credito(usuario):
                    return
                if url.path == "/api/credito/avalista/cliente":  # id=12: a razão social e o CNPJ de um cliente do ERP
                    return self._json(self.app.avalistas.cliente(q.get("id"), self._ids(usuario)))
                if url.path == "/api/credito/avalista/pdf":  # id=7: o contrato guardado, em PDF
                    conteudo, nome = self.app.avalistas.pdf(q.get("id"))
                    log.info("%s baixou o contrato de avalista %s (%s KB)", usuario["login"], q.get("id"),
                             len(conteudo) // 1024)
                    return self._baixavel(conteudo, TIPO_PDF, nome)
                # busca=texto: a compradora, quem garante, o CNPJ ou o CPF; id=7: esse contrato inteiro, para o formulário
                return self._json(self.app.avalistas.listar(usuario, q.get("busca"), q.get("id")))
            if url.path in ("/api/manejo", "/api/manejo/historico"):
                if not self._pode_manejo(usuario):
                    return
                ids = self._ids(usuario)  # só os clientes dos vendedores do acesso (o administrador: todos)
                if url.path == "/api/manejo/historico":  # cliente=12: as sugestões dele em todos os meses
                    return self._json(self.app.manejo.historico(usuario, ids, q.get("cliente")))
                # mes=2026-11 (vazio = a lista aberta, ou a mais recente)
                return self._json(self.app.manejo.listar(usuario, ids, q.get("mes")))
            if url.path == "/api/manejo/config":  # as regras e quem justifica (só o administrador)
                return self._json(self._config_manejo())
            if url.path in ("/api/crm", "/api/crm/cliente", "/api/crm/excel"):
                if "crm" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página CRM", HTTPStatus.FORBIDDEN)
                ids = self._ids(usuario)  # os clientes da carteira dos vendedores do acesso (o administrador: todos)
                if url.path == "/api/crm/cliente":  # id=12: o porquê da nota do cliente
                    return self._json(self.app.crm.cliente(ids, q.get("id")))
                if url.path == "/api/crm/excel":  # a lista inteira do acesso de quem baixa
                    conteudo, nome = self.app.crm.excel(ids)
                    log.info("%s baixou %s (%s KB)", usuario["login"], nome, len(conteudo) // 1024)
                    return self._baixavel(conteudo, TIPOS_ARQUIVO[EXCEL][1], nome)
                return self._json(self.app.crm.listar(ids))
            if url.path == "/api/crm/config":  # as regras, o mix ideal e os custos (só o administrador)
                return self._json(self.app.crm.config_dados())
            if url.path == "/api/projecoes/config":
                return self._json(self._config_projecoes())
            if url.path == "/api/assistente/info":
                if not self._pode_assistente(usuario):
                    return
                return self._json({**self.app.assistente.info(usuario, *escopo_vendedores(usuario)),
                                   "gestao": "gestao" in paginas_permitidas(usuario)})
            if url.path in ("/api/assistente/conversas", "/api/assistente/conversa"):
                return self._ler_historico(usuario, url.path, q)
            if url.path == "/api/assistente/arquivo":  # id=…: o Excel ou o PDF que o Assistente preparou
                return self._baixar_arquivo(usuario, q)
            if url.path == "/api/assistente/config":
                return self._json(self._config_assistente())
            if url.path in ROTAS_GESTAO_LER:
                return self._ler_gestao(usuario, url.path, q)
            if url.path == "/api/gestao/config":
                return self._json(self._config_gestao())
            if url.path in ROTAS_AGENDA_LER:
                return self._ler_agenda(usuario, url.path, q)
            if url.path in ("/api/avisos", "/api/notificacoes"):  # o que o painel confere a cada minuto; o sino
                return self._avisos(usuario, url.path)
            if url.path == "/api/aplicativos":  # os aplicativos conectados pela API pública (menu do usuário)
                return self._json({"aplicativos": self.app.usuarios.chaves(usuario["id"])})
            if url.path == "/api/config":
                return self._json({"config": self.app.configuracao.atual(), "catalogo": self.app.calc.catalogo(),
                                   **self._visualizadores()})
            if url.path == "/api/calendario":
                return self._json(self.app.calc.calendario_ano(int(q.get("ano", dt.date.today().year))))
            if url.path == "/api/usuarios":
                return self._json(self._config_usuarios())
            return self._erro("rota desconhecida", HTTPStatus.NOT_FOUND)
        except CONEXAO_PERDIDA:
            return
        except BancoForaDoAr as e:
            return self._banco_fora_do_ar(e)
        except NaoEncontrada as e:
            return self._erro(str(e), HTTPStatus.NOT_FOUND)
        except PermissionError as e:  # ex.: região fora do acesso na Gestão
            return self._erro(str(e), HTTPStatus.FORBIDDEN)
        except RuntimeError as e:
            return self._erro(str(e), HTTPStatus.SERVICE_UNAVAILABLE)
        except (ValueError, KeyError) as e:
            return self._erro(f"parâmetro inválido: {e}")
        except Exception as e:
            log.error("erro em %s\n%s", self.path, traceback.format_exc())
            return self._erro(f"erro interno: {e}", HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self):
        url = urlparse(self.path)
        if url.path.startswith(PREFIXO_API):  # sem cookie: a conferência de origem é outra (_api)
            return self._api("POST", url)
        try:
            if not self._mesma_origem():
                return self._erro("pedido de outro site recusado", HTTPStatus.FORBIDDEN)
            if url.path == "/api/login":
                return self._login(self._corpo_json())
            if url.path == "/api/primeiro-acesso":
                return self._primeiro_acesso(self._corpo_json())
            if url.path == "/api/sair":
                return self._json({"ok": True}, cookie=f"{COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0")
            if url.path == ROTA_RECEBER:
                return self._receber()
            if url.path == ROTA_SINAL:
                return self._sinal()
            usuario = self._usuario()
            if not self._autorizado(usuario, url.path):
                return
            if url.path == "/api/minha-senha":
                corpo = self._corpo_json()
                self.app.usuarios.trocar_senha(usuario["login"], corpo.get("atual"), corpo.get("nova"))
                log.info("%s trocou a própria senha", usuario["login"])
                return self._json({"ok": True}, cookie=self._cookie_login(usuario["id"], usuario["lembrar"]))
            if url.path == "/api/usuarios":
                return self._salvar_usuario(usuario, self._corpo_json())
            if url.path == "/api/usuarios/excluir":
                login = str(self._corpo_json().get("login") or "")
                if login == usuario["login"]:
                    raise ValueError("você não pode excluir o próprio acesso")
                self.app.usuarios.excluir(login)  # as conversas do Assistente saem junto
                log.info("%s excluiu o acesso de %s", usuario["login"], login)
                return self._json({"ok": True, "usuarios": self.app.usuarios.listar()})
            if url.path == "/api/config":
                return self._salvar_config_metas(usuario, self._corpo_json())
            if url.path == "/api/projecoes/config":
                return self._salvar_config_projecoes(usuario, self._corpo_json())
            if url.path == "/api/sugestao/config":
                corpo = self._corpo_json()
                self.app.config_sugestao.salvar(corpo.get("config") or {}, usuario)
                log.info("%s salvou as regras da Sugestão de Metas", usuario["login"])
                return self._json({"ok": True, **self.app.sugestao.config_dados(corpo.get("mes"))})
            if url.path == "/api/premiacoes/config":
                return self._salvar_config_premiacoes(usuario, self._corpo_json())
            if url.path == "/api/sugestao/aprovacao":
                corpo = self._corpo_json()
                itens = corpo.get("itens")
                r = self.app.sugestao.aprovar(corpo.get("estado"), corpo.get("mes"), itens, usuario)
                log.info("%s gravou a aprovação de metas do %s em %s (%s vendedor(es))", usuario["login"], r["estado"],
                         r["mes"]["meta"], len(itens))
                return self._json({"ok": True, **r})
            if url.path == "/api/sugestao/ajustes":  # a meta de volume de linhas da sugestão, na própria página
                corpo = self._corpo_json()
                r = self.app.sugestao.ajustar(corpo.get("estado"), corpo.get("mes"), corpo.get("itens"), usuario)
                log.info("%s gravou %s ajuste(s) de volume da sugestão do %s em %s%s", usuario["login"], r["gravados"],
                         r["estado"], r["mes"], f" (aprovadas alteradas: {', '.join(r['aprovadas'])})"
                         if r["aprovadas"] else "")
                return self._json({"ok": True, **r})
            if url.path in ("/api/credito/reanalise", "/api/credito/reanalise/excluir"):
                return self._mudar_reanalise(usuario, url.path, self._corpo_json())
            if url.path in ("/api/credito/serasa", "/api/credito/serasa/excluir"):
                return self._mudar_serasa(usuario, url.path, {k: v[-1] for k, v in parse_qs(url.query).items()})
            if url.path in ("/api/credito/capa", "/api/credito/capa/serasa", "/api/credito/capa/calcular",
                            "/api/credito/capa/editar", "/api/credito/capa/excluir"):
                return self._mudar_capa(usuario, url.path)
            if url.path in ("/api/credito/avalista", "/api/credito/avalista/conferir", "/api/credito/avalista/excluir",
                            "/api/credito/avalista/fornecedor"):
                return self._mudar_avalista(usuario, url.path, self._corpo_json())
            if url.path in ("/api/credito/liberacao", "/api/credito/liberacao/voltar", "/api/credito/liberacao/resolver"):
                return self._mudar_liberacao(usuario, url.path, self._corpo_json())
            if url.path == "/api/credito/gravar":  # o limite e o prazo da decisão mais recente, no ERP
                return self._gravar_no_erp(usuario, self._corpo_json())
            if url.path == "/api/credito/config":
                cfg = self.app.config_credito.salvar(self._corpo_json().get("config") or {}, usuario)
                log.info("%s salvou as regras do crédito: %s", usuario["login"], cfg)
                return self._json({"ok": True, **self._config_credito(cfg)})
            if url.path in ("/api/manejo/justificar", "/api/manejo/veredito"):
                return self._mudar_manejo(usuario, url.path, self._corpo_json())
            if url.path == "/api/metas/clientes/exportar":  # a lista da janela da página Metas, em Excel ou PDF (só lê)
                if "metas" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página de Metas", HTTPStatus.FORBIDDEN)
                corpo = self._corpo_json()
                if str(corpo.get("visao") or "es") not in self._visoes_do_acesso(usuario):
                    return self._erro("seu acesso não inclui esta visão", HTTPStatus.FORBIDDEN)
                conteudo, nome, formato = self.app.metas_clientes.exportar_metas(usuario, corpo, self._ids(usuario))
                log.info("%s baixou %s (%s KB)", usuario["login"], nome, len(conteudo) // 1024)
                return self._baixavel(conteudo, TIPOS_ARQUIVO[formato][1], nome)
            if url.path == "/api/gestao/desempenho/clientes/exportar":  # a lista do painel de desempenho (só lê)
                if not self._pode_equipe(usuario):
                    return
                corpo = self._corpo_json()
                d = self.app.gestao.desempenho_clientes(usuario, escopo_vendedores(usuario), corpo.get("regiao"),
                                                        corpo.get("periodo"), corpo.get("lista"), corpo.get("vendedor"))
                conteudo, nome, formato = self.app.gestao.listas_clientes.exportar_painel(usuario, corpo, d)
                log.info("%s baixou %s (%s KB)", usuario["login"], nome, len(conteudo) // 1024)
                return self._baixavel(conteudo, TIPOS_ARQUIVO[formato][1], nome)
            if url.path == "/api/manejo/exportar":  # a tabela como está na tela, em Excel ou PDF (só lê)
                if not self._pode_manejo(usuario):
                    return
                conteudo, nome, formato = self.app.manejo.exportar(usuario, self._ids(usuario), self._corpo_json())
                log.info("%s baixou %s (%s KB)", usuario["login"], nome, len(conteudo) // 1024)
                return self._baixavel(conteudo, TIPOS_ARQUIVO[formato][1], nome)
            if url.path.startswith("/api/rh/custo/"):
                return self._mudar_custo(usuario, url.path, {k: v[-1] for k, v in parse_qs(url.query).items()})
            if url.path == "/api/inadimplencia/exportar":  # a lista de cobrança como está na tela, em Excel ou PDF (só lê)
                if "inadimplencia" not in paginas_permitidas(usuario):
                    return self._erro("seu acesso não inclui a página Inadimplência", HTTPStatus.FORBIDDEN)
                permitidos, equipes = escopo_vendedores(usuario)
                conteudo, nome, formato = self.app.inadimplencia.exportar(usuario, self._corpo_json(), permitidos, equipes)
                log.info("%s baixou %s (%s KB)", usuario["login"], nome, len(conteudo) // 1024)
                return self._baixavel(conteudo, TIPOS_ARQUIVO[formato][1], nome)
            if url.path == "/api/manejo/config":
                return self._salvar_config_manejo(usuario, self._corpo_json())
            if url.path == "/api/crm/config":
                self.app.config_crm.salvar(self._corpo_json().get("config") or {}, usuario)
                log.info("%s salvou as regras do CRM", usuario["login"])
                return self._json({"ok": True, **self.app.crm.config_dados()})
            if url.path == "/api/crm/custos/importar":  # o corpo é a planilha .xlsx; nada é gravado (a tela mostra antes)
                tamanho = int(self.headers.get("Content-Length") or 0)
                if tamanho > MAX_PLANILHA_CUSTOS:
                    raise ValueError(f"a planilha passou de {MAX_PLANILHA_CUSTOS // (1024 * 1024)} MB")
                conteudo = self.rfile.read(tamanho) if tamanho else b""
                return self._json({"ok": True, **self.app.crm.importar_custos(conteudo)})
            if url.path == "/api/assistente":
                return self._perguntar(usuario, self._corpo_json())
            if url.path == "/api/assistente/config":  # os limites (só o administrador: ROTAS_ADMIN)
                return self._salvar_config_assistente(usuario, self._corpo_json())
            if url.path in ("/api/assistente/conversa/renomear", "/api/assistente/conversa/excluir"):
                return self._mudar_historico(usuario, url.path, self._corpo_json())
            if url.path in ROTAS_GESTAO_MUDAR:
                return self._mudar_gestao(usuario, url.path, self._corpo_json())
            if url.path == "/api/gestao/config":
                return self._salvar_config_gestao(usuario, self._corpo_json())
            if url.path in ("/api/notificacoes/lidas", "/api/notificacoes/excluir"):  # ids, ou todas
                return self._mudar_notificacoes(usuario, url.path, self._corpo_json())
            if url.path == "/api/aplicativos/desconectar":  # id: a chave; a resposta traz a lista como ficou
                id_ = self._corpo_json().get("id")
                if not self.app.usuarios.revogar_chave(usuario["id"], id_):
                    raise NaoEncontrada("aplicativo não encontrado; ele pode já ter sido desconectado")
                log.info("%s desconectou o aplicativo da chave %s", usuario["login"], id_)
                return self._json({"ok": True, "aplicativos": self.app.usuarios.chaves(usuario["id"])})
            if url.path in ROTAS_AGENDA_MUDAR:
                return self._mudar_agenda(usuario, url.path, self._corpo_json())
            if url.path == "/api/config/padrao":
                log.info("%s restaurou o padrão das regras de Metas", usuario["login"])
                return self._json({"ok": True, "config": self.app.configuracao.restaurar_padrao(usuario)})
            if url.path == "/api/calendario":
                corpo = self._corpo_json()
                return self._json(self.app.calc.calendario_ano(int(corpo["ano"]), corpo.get("config")))
            if url.path == "/api/sincronizacao/pedir":  # só o administrador (ROTAS_ADMIN)
                return self._json(self.app.sincronizacao.pedir(usuario))
            if url.path == "/api/atualizar":
                if self.app.vps:
                    raise ValueError("neste servidor os dados chegam do computador da empresa, depois de cada "
                                     "cópia nova do banco")
                iniciou = self.app.cache.atualizar_em_segundo_plano()
                return self._json({"ok": True, "iniciou": iniciou})
            return self._erro("rota desconhecida", HTTPStatus.NOT_FOUND)
        except CONEXAO_PERDIDA:
            return
        except BancoForaDoAr as e:
            return self._banco_fora_do_ar(e)
        except NaoEncontrada as e:
            return self._erro(str(e), HTTPStatus.NOT_FOUND)
        except PermissionError as e:  # ex.: só o administrador lança campanhas
            return self._erro(str(e), HTTPStatus.FORBIDDEN)
        except RuntimeError as e:  # dados ainda não prontos (ex.: lançar uma campanha antes da primeira extração)
            return self._erro(str(e), HTTPStatus.SERVICE_UNAVAILABLE)
        except (ValueError, KeyError) as e:
            return self._erro(str(e))
        except Exception as e:
            log.error("erro em %s\n%s", self.path, traceback.format_exc())
            return self._erro(f"erro interno: {e}", HTTPStatus.INTERNAL_SERVER_ERROR)


def definir_senha(ini: configparser.ConfigParser, login: str) -> None:
    """Uso pelo terminal: recupera o acesso quando ninguém lembra a senha de administrador. No VPS o banco só é
    visto de dentro do Docker: docker compose exec bi python app.py --senha LOGIN."""
    login = login.strip().lower()
    banco = Banco(ini, raiz=RAIZ)
    try:
        usuarios = Usuarios(banco)
        existe = usuarios.obter(login) is not None
        print(f"{'Nova senha para' if existe else 'Criando o administrador'} {login}")
        senha = getpass.getpass("Senha: ")
        if senha != getpass.getpass("Repita a senha: "):
            sys.exit("As senhas não conferem.")
        usuarios.definir_senha(login, senha)
    except BancoForaDoAr as e:
        sys.exit(f"Não foi possível: {e.aviso}.")
    except ValueError as e:
        sys.exit(f"Não foi possível: {e}.")
    finally:
        banco.fechar()
    print("Pronto. As sessões abertas desse usuário foram encerradas." if existe else "Administrador criado.")


def simular(ini: configparser.ConfigParser, args) -> None:
    """Uso pelo terminal: a meta de venda de cada dia do mês de um vendedor (a expectativa diária do painel de
    desempenho), com os dados do cache, para conferir a conta à mão. No VPS: docker compose exec bi python app.py
    --simular ... (a planilha fica dentro do container; use uma pasta montada, como dados/)."""
    from bi.simulacao import gravar_planilha, texto

    try:
        mes = dt.date.fromisoformat(f"{args.mes}-01") if args.mes else None
        hoje = dt.date.fromisoformat(args.hoje) if args.hoje else None
    except ValueError:
        sys.exit("Use --mes AAAA-MM e --hoje AAAA-MM-DD.")
    app = Aplicacao(ini)
    try:
        if not app.cache.pronto():
            sys.exit("Os dados ainda não foram preparados: abra o painel uma vez (ou espere a atualização) e rode de novo.")
        r = app.gestao.simular(args.simular, args.meta, mes, hoje, args.faturado)
        print(texto(r))
        if args.planilha:
            print(f"\nPlanilha gravada em {gravar_planilha(r, args.planilha)}")
    except (ValueError, SemDados) as e:
        sys.exit(f"Não foi possível: {e}.")
    except BancoForaDoAr as e:
        sys.exit(f"Não foi possível: {e.aviso}.")
    finally:
        app.banco.fechar()


def enderecos_na_rede() -> list[str]:
    try:
        return sorted({ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if not ip.startswith("127.")})
    except OSError:
        return []


def main() -> None:
    ap = argparse.ArgumentParser(description="BI de Metas Mais Vida")
    ap.add_argument("--porta", type=int)
    ap.add_argument("--endereco", help="127.0.0.1 = só esta máquina; 0.0.0.0 = toda a rede")
    ap.add_argument("--sem-navegador", action="store_true")
    ap.add_argument("--senha", metavar="LOGIN", help="define a senha do usuário (cria um administrador se não existir)")
    ap.add_argument("--gerar-chave", action="store_true", help="gera uma chave para [publicacao] no config.ini")
    ap.add_argument("--simular", metavar="VENDEDOR", help="simula a meta de venda de cada dia do mês de um vendedor "
                                                           "(código ou nome) e sai")
    ap.add_argument("--meta", type=float, help="com --simular: a meta do mês em R$ (sem ela, a da planilha)")
    ap.add_argument("--mes", help="com --simular: o mês, AAAA-MM (sem ele, o de hoje)")
    ap.add_argument("--hoje", help="com --simular: o dia de hoje da simulação, AAAA-MM-DD (sem ele, hoje)")
    ap.add_argument("--faturado", type=float, help="com --simular: o faturado no mês até ontem (sem ele, o real)")
    ap.add_argument("--planilha", help="com --simular: grava também a simulação neste arquivo .xlsx")
    args = ap.parse_args()
    if args.gerar_chave:
        return print(f"Coloque esta linha em [publicacao] no config.ini do PC e do VPS:\nchave = {gerar_chave()}\n"
                     "(para [google], só no VPS, rode de novo e use outra chave)")

    # config.exemplo.ini traz os caminhos padrão; o config.ini (opcional, fora do repositório) sobrepõe o que
    # tiver, como a senha do banco. Sem ele o painel abre do mesmo jeito e avisa que falta a senha.
    ini = configparser.ConfigParser()
    ini.read([RAIZ / "config.exemplo.ini", RAIZ / "config.ini"], encoding="utf-8")
    if args.senha:
        return definir_senha(ini, args.senha)
    if args.simular:
        return simular(ini, args)
    porta = args.porta or ini.getint("servidor", "porta", fallback=8050)
    endereco = args.endereco or ini.get("servidor", "endereco", fallback="127.0.0.1")

    (RAIZ / "logs").mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(RAIZ / "logs" / "bi.log", encoding="utf-8")])

    if not (RAIZ / "config.ini").exists():
        log.warning("sem config.ini: usando os caminhos de config.exemplo.ini; o ERP só é lido depois que "
                    "config.ini tiver a senha do banco")
    app = Aplicacao(ini)
    Manipulador.app = app
    if app.vps:
        log.info("modo VPS: os dados chegam do coletor ou do computador da empresa (%s)",
                 f"dados até {app.cache.info.get('data_ref')}" if app.cache.pronto() else "nenhum envio recebido ainda")
    elif app.cache.desatualizado():
        log.info("preparando os dados a partir da cópia do banco…")
        app.cache.atualizar_em_segundo_plano()
    if app.envio and app.envio.ativo:
        log.info("depois de cada atualização, os dados vão para %s", app.envio.destino)
    app.banco.iniciar()  # se não der, só avisa no log: o envio ao VPS (logo abaixo) não depende do banco
    app.vigiar_em_segundo_plano()

    servidor = ThreadingHTTPServer((endereco, porta), Manipulador)
    local = f"http://127.0.0.1:{porta}"
    log.info("BI de Metas no ar em %s (Ctrl+C para encerrar)", local)
    if endereco not in ("127.0.0.1", "localhost"):
        for ip in enderecos_na_rede():
            log.info("outros computadores da rede: http://%s:%s", ip, porta)
    try:
        if app.usuarios.vazio():
            log.info("nenhum usuário cadastrado: abra %s neste computador para criar o administrador", local)
    except BancoForaDoAr:
        pass  # banco.iniciar() já avisou
    if not args.sem_navegador:
        threading.Timer(1.0, lambda: webbrowser.open(local)).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
