"""As tabelas do banco do painel (PostgreSQL) que o Assistente consulta com consultar_sql, além do cache do ERP.

O que é: o que as pessoas registram no painel (tarefas da agenda, capas e reanálises de crédito, dados do Serasa,
contratos de avalista, o Manejo da Base, as observações dos vendedores) e, para o administrador, o próprio sistema
(usuários e acessos, as regras salvas em cada Configurar, as metas aprovadas e o uso do Assistente).

Como entra: cada tabela é uma tabela extra do Assistente (TabelasExtras em bi/assistente.py): montada na hora, numa
transação só de leitura, só quando a consulta a cita, no cursor de uma pergunta e de uma pessoa. A IA nunca fala com
o PostgreSQL: recebe as linhas que este módulo escolheu.

Quem vê: cada tabela repete o corte da página de onde vem (quem não vê na página não vê aqui), com as mesmas contas da
página sempre que elas existem prontas (Manejo._linhas, Credito._do_acesso, Usuarios.listar):
- tarefas, pessoas, subtarefas, justificativas e avisos do sino: só os da própria pessoa (as tarefas de que participa),
  para quem tem a página Gestão; nem o administrador vê as dos outros, como na agenda;
- crédito: para quem tem a página Reavaliação de Crédito. Capas: as dos vendedores do acesso e as que a pessoa
  registrou. Reanálises e Serasa: as dos clientes dos vendedores do acesso. Avalistas: todos, como na página;
- Manejo da Base: as linhas dos vendedores do acesso, para quem tem a página;
- observações dos vendedores e dias de atendimento das áreas: para quem tem a Gestão (as observações, só dos vendedores
  do acesso);
- usuários, regras, metas aprovadas, ajustes de volume e uso do Assistente: só o administrador.

O que nunca entra: senhas e contador de sessão, o segredo que assina os logins (tabela parametros), as autorizações do
Google, as chaves da API, as conversas e a agenda dos outros. Dos contratos de avalista ficam de fora o CPF de quem
garante e os dados digitados (endereços, representantes); das regras do contrato de avalista, os dados. As campanhas
e as atividades da agenda continuam pelas ferramentas próprias (listar_acoes, andamento_acao, ver_agenda).

Os nomes e as colunas daqui estão descritos para a IA no ESQUEMA de bi/assistente.py; tests/test_tabelas_painel.py
confere que os dois batem e que cada corte funciona.
"""
from __future__ import annotations

import datetime as dt
import json

from .acesso import PAGINAS, eh_admin
from .manejo import Manejo, _evento
from .tarefas import _vence_em

MAX_LINHAS = 5000        # de uma tabela (as do painel são pequenas: o que as pessoas registram)
MAX_AVISOS = 200         # avisos do sino da pessoa
MAX_USO = 20000          # perguntas ao Assistente
DIAS_USO = 400           # dias de uso do Assistente
MAX_PERGUNTA = 500       # letras da pergunta no uso do Assistente
DIAS_ISO = {1: "segunda", 2: "terça", 3: "quarta", 4: "quinta", 5: "sexta", 6: "sábado", 7: "domingo"}
ADMIN = "admin"          # requisito: só o administrador
REGRAS_SEM_DADOS = ("avalista",)  # regras cujo conteúdo não vai para a IA (dados pessoais do contrato)


# --- conversões para o DuckDB (texto ISO, que o INSERT converte para a coluna) -----------------
def _ts(v) -> str | None:
    """Data e hora no fuso deste computador, sem o fuso (aceita também o texto ISO que bi/banco.py hora devolve)."""
    if v is None:
        return None
    if isinstance(v, str):
        return v.replace("T", " ")
    if v.tzinfo is not None:
        v = v.astimezone().replace(tzinfo=None)
    return v.replace(microsecond=0).isoformat(sep=" ")


def _d(v) -> str | None:
    return v.isoformat() if v else None


def _h(v) -> str | None:
    return v.strftime("%H:%M") if v else None


def _n(v) -> float | None:
    return None if v is None else float(v)


def _j(v) -> str | None:
    return None if v is None else json.dumps(v, ensure_ascii=False, default=str)


def _lista(v) -> str | None:
    return None if v is None else ", ".join(str(x) for x in v)


# --- as tabelas ------------------------------------------------------------------------------------
# nome -> (requisito: uma página de bi/acesso.py PAGINAS ou ADMIN, colunas do CREATE TABLE, método que carrega)
TABELAS = {
    "tarefas": ("gestao", "id_tarefa BIGINT, titulo VARCHAR, descricao VARCHAR, prazo DATE, hora VARCHAR, "
                "vence_em TIMESTAMP, atrasada BOOLEAN, criada_por VARCHAR, voce_criou BOOLEAN, iniciada_em TIMESTAMP, "
                "concluida_em TIMESTAMP, concluida_por VARCHAR, criada_em TIMESTAMP", "_tarefas"),
    "tarefas_pessoas": ("gestao", "id_tarefa BIGINT, pessoa VARCHAR, voce BOOLEAN, autonomia BOOLEAN",
                        "_tarefas_pessoas"),
    "subtarefas": ("gestao", "id_subtarefa BIGINT, id_tarefa BIGINT, titulo VARCHAR, descricao VARCHAR, "
                   "responsavel VARCHAR, sua BOOLEAN, inicio DATE, prazo DATE, hora VARCHAR, vence_em TIMESTAMP, "
                   "atrasada BOOLEAN, automatica BOOLEAN, iniciada_em TIMESTAMP, concluida_em TIMESTAMP, "
                   "concluida_por VARCHAR, criada_por VARCHAR, criada_em TIMESTAMP", "_subtarefas"),
    "tarefas_justificativas": ("gestao", "id_tarefa BIGINT, id_subtarefa BIGINT, quem VARCHAR, prazo DATE, "
                               "hora VARCHAR, texto VARCHAR, criada_em TIMESTAMP", "_justificativas"),
    "avisos_sino": ("gestao", "tipo VARCHAR, texto VARCHAR, autor VARCHAR, criada_em TIMESTAMP, lida BOOLEAN, "
                    "id_tarefa BIGINT, id_subtarefa BIGINT", "_avisos"),
    "credito_capas": ("credito", "id_capa BIGINT, tipo VARCHAR, id_cliente INTEGER, cnpj VARCHAR, cliente VARCHAR, "
                      "razao_social VARCHAR, id_vendedor INTEGER, vendedor VARCHAR, porte VARCHAR, pontos INTEGER, "
                      "faixa INTEGER, limite_sugerido DOUBLE, limite_maximo DOUBLE, limite_antes DOUBLE, "
                      "prazo_antes VARCHAR, limite_concedido DOUBLE, prazo_concedido VARCHAR, observacoes VARCHAR, "
                      "justificativa VARCHAR, respostas VARCHAR, indicacao VARCHAR, passou_do_bloqueio VARCHAR, "
                      "feita_em TIMESTAMP, feita_por VARCHAR, editada_em TIMESTAMP, editada_por VARCHAR, "
                      "id_serasa BIGINT, score_serasa INTEGER, serasa_emitido_em TIMESTAMP", "_capas"),
    "credito_serasa": ("credito", "id_serasa BIGINT, id_cliente INTEGER, cliente VARCHAR, cnpj VARCHAR, "
                       "razao_social VARCHAR, emitido_em TIMESTAMP, fundacao DATE, score INTEGER, dados VARCHAR, "
                       "enviado_em TIMESTAMP, enviado_por VARCHAR", "_serasa"),
    "credito_reanalises": ("credito", "id_reanalise BIGINT, id_cliente INTEGER, cliente VARCHAR, limite_antes DOUBLE, "
                           "prazo_antes VARCHAR, limite_pedido DOUBLE, limite_liberado DOUBLE, prazo_liberado VARCHAR, "
                           "justificativa VARCHAR, parecer VARCHAR, parecer_liberado VARCHAR, limite_sugerido DOUBLE, "
                           "dados_ate TIMESTAMP, retrato VARCHAR, feita_em TIMESTAMP, feita_por VARCHAR, "
                           "passou_do_bloqueio VARCHAR", "_reanalises"),
    "credito_avalistas": ("credito", "id_contrato BIGINT, tipo VARCHAR, id_cliente INTEGER, compradora VARCHAR, "
                          "compradora_cnpj VARCHAR, garantidor VARCHAR, garantidor_cnpj VARCHAR, feito_em TIMESTAMP, "
                          "feito_por VARCHAR, editado_em TIMESTAMP, editado_por VARCHAR", "_avalistas"),
    "manejo_sugestoes": ("manejo", "id_sugestao BIGINT, mes DATE, prazo_da_lista DATE, lista VARCHAR, "
                         "situacao VARCHAR, id_cliente INTEGER, cliente VARCHAR, id_vendedor INTEGER, vendedor VARCHAR, "
                         "id_vendedor_entrada INTEGER, entrou_em DATE, dias_sem_compra INTEGER, ultima_compra DATE, "
                         "fatos VARCHAR, resposta VARCHAR, resposta_texto VARCHAR, resposta_por VARCHAR, "
                         "resposta_em TIMESTAMP, resposta_fora_do_prazo BOOLEAN, veredito VARCHAR, "
                         "veredito_texto VARCHAR, veredito_por VARCHAR, veredito_em TIMESTAMP, encerrada_em DATE, "
                         "encerrada_motivo VARCHAR", "_manejo"),
    "manejo_eventos": ("manejo", "id_sugestao BIGINT, tipo VARCHAR, decisao VARCHAR, texto VARCHAR, por VARCHAR, "
                       "em TIMESTAMP, fora_do_prazo BOOLEAN", "_manejo_eventos"),
    "gestao_observacoes": ("gestao", "id_vendedor INTEGER, texto VARCHAR, criada_em TIMESTAMP, criada_por VARCHAR",
                           "_observacoes"),
    "areas_atendimento": ("gestao", "id_area INTEGER, area VARCHAR, dias VARCHAR, atualizada_em TIMESTAMP, "
                          "atualizada_por VARCHAR", "_areas"),
    "areas_faturamento": ("gestao", "id_area INTEGER, area VARCHAR, dias VARCHAR, quinzenal BOOLEAN, "
                          "quinzenal_desde DATE, atualizada_em TIMESTAMP, atualizada_por VARCHAR",
                          "_areas_faturamento"),
    "metas_aprovadas": (ADMIN, "mes DATE, id_vendedor INTEGER, vendedor VARCHAR, estado VARCHAR, em_vigor BOOLEAN, "
                        "aprovada BOOLEAN, meta_faturamento DOUBLE, meta_mussarela DOUBLE, meta_outras DOUBLE, "
                        "meta_clientes INTEGER, sugerida_faturamento DOUBLE, sugerida_mussarela DOUBLE, "
                        "clientes_carteira INTEGER, clientes_dia DATE, produtos VARCHAR, salva_em TIMESTAMP, "
                        "salva_por VARCHAR", "_metas_aprovadas"),
    "sugestao_ajustes": (ADMIN, "mes DATE, id_vendedor INTEGER, id_area INTEGER, id_produto INTEGER, "
                         "meta_volume DOUBLE, salva_em TIMESTAMP, salva_por VARCHAR", "_ajustes"),
    "painel_usuarios": (ADMIN, "login VARCHAR, nome VARCHAR, papel VARCHAR, ativo BOOLEAN, paginas VARCHAR, "
                        "abas_metas VARCHAR, vendedores_modo VARCHAR, vendedores_equipes VARCHAR, "
                        "vendedores_ids VARCHAR, premiacoes_abas VARCHAR, premiacoes_supervisores VARCHAR, "
                        "justifica_manejo BOOLEAN, criado_em TIMESTAMP, ultimo_acesso TIMESTAMP", "_usuarios"),
    "painel_regras": (ADMIN, "id_versao BIGINT, regra VARCHAR, atual BOOLEAN, salva_em TIMESTAMP, salva_por VARCHAR, "
                      "dados VARCHAR", "_regras"),
    "assistente_uso": (ADMIN, "quando TIMESTAMP, pessoa VARCHAR, login VARCHAR, pergunta VARCHAR, custo_usd DOUBLE, "
                       "segundos DOUBLE, consultas INTEGER, chamadas INTEGER, entrada INTEGER, saida INTEGER, "
                       "modelo VARCHAR, erro VARCHAR, aviso VARCHAR", "_uso"),
}


def colunas_de(nome: str) -> list[str]:
    return [c.split()[0] for c in TABELAS[nome][1].split(", ")]


class TabelasDoPainel:
    def __init__(self, banco, credito, usuarios, manejo, *, agora=None):
        """banco: bi/banco.py. credito: bi/credito.py (quais clientes são dos vendedores do acesso). usuarios:
        bi/acesso.py Usuarios (a lista sem a senha). manejo: bi/manejo.py (o "hoje" e a situação das linhas).
        agora: para os testes (padrão: o relógio)."""
        self.banco = banco
        self.credito = credito
        self.usuarios = usuarios
        self.manejo = manejo
        self.agora = agora or dt.datetime.now

    def extras(self, usuario: dict, paginas, ids) -> tuple[dict, dict]:
        """(tabelas, negadas) para TabelasExtras: as tabelas que esta pessoa tem e, das outras, o motivo. paginas: as
        do acesso dela. ids: função que devolve os vendedores do acesso (None = todos), chamada só quando uma tabela
        que depende deles é montada."""
        admin, tem = eh_admin(usuario), set(paginas or ())
        tabelas, negadas = {}, {}
        for nome, (requisito, colunas, metodo) in TABELAS.items():
            if requisito == ADMIN:
                pode, motivo = admin, f"a tabela {nome} só existe para o administrador"
            else:
                pode = requisito in tem
                motivo = f"a tabela {nome} só existe para quem tem a página {PAGINAS[requisito]}"
            if pode:
                tabelas[nome] = (colunas, lambda m=metodo: self._carregar(m, usuario, ids))
            else:
                negadas[nome] = motivo
        return tabelas, negadas

    def _carregar(self, metodo: str, usuario: dict, ids) -> list[tuple]:
        with self.banco.conexao() as con:
            con.execute("SET TRANSACTION READ ONLY")
            return getattr(self, metodo)(con, usuario, ids)

    @staticmethod
    def _dos_vendedores(coluna: str, ids) -> tuple[str, list]:
        """(condição SQL, parâmetros): a coluna é um dos vendedores do acesso (None = todos)."""
        return ("TRUE", []) if ids is None else (f"{coluna} = ANY(%s)", [sorted(ids)])

    def _clientes_do_acesso(self, clientes, ids) -> set[int] | None:
        """Quais desses clientes são dos vendedores do acesso, pela mesma regra da página de Crédito (da carteira de um
        deles ou com algum título de um deles). None = todos (sem limite de vendedores)."""
        if ids is None:
            return None
        clientes = sorted({int(c) for c in clientes if c is not None})
        if not clientes or not ids:
            return set()
        self.credito._conferir()
        condicao, params = self.credito._do_acesso(ids)
        return {r[0] for r in self.credito.cache.consulta(
            f"SELECT c.id FROM clientes c WHERE c.id IN (SELECT unnest(?::INTEGER[])) AND {condicao}",
            [clientes, *params])}

    # --- tarefas da agenda (só as da pessoa) -----------------------------------------------------
    def _atrasada(self, prazo, hora, concluida_em) -> tuple[str, bool]:
        vence = _vence_em(prazo, hora)
        return _ts(vence), concluida_em is None and self.agora() > vence

    def _tarefas(self, con, usuario, ids) -> list[tuple]:
        saida = []
        for id_, titulo, descricao, prazo, hora, criador, eu_criei, iniciada, concluida, por, criada in con.execute(
                "SELECT t.id, t.titulo, t.descricao, t.prazo, t.hora, u.nome, t.criador = %s, t.iniciada_em, "
                "t.concluida_em, c.nome, t.criada_em FROM agenda_tarefas t "
                "JOIN agenda_tarefa_pessoas eu ON eu.tarefa = t.id AND eu.usuario = %s "
                "JOIN usuarios u ON u.id = t.criador LEFT JOIN usuarios c ON c.id = t.concluida_por "
                "ORDER BY t.prazo, t.id LIMIT %s", [usuario["id"], usuario["id"], MAX_LINHAS]):
            vence, atrasada = self._atrasada(prazo, hora, concluida)
            saida.append((id_, titulo, descricao, _d(prazo), _h(hora), vence, atrasada, criador, eu_criei, _ts(iniciada),
                          _ts(concluida), por, _ts(criada)))
        return saida

    def _tarefas_pessoas(self, con, usuario, ids) -> list[tuple]:
        return [tuple(r) for r in con.execute(
            "SELECT p.tarefa, u.nome, p.usuario = %s, p.autonomia FROM agenda_tarefa_pessoas p "
            "JOIN agenda_tarefa_pessoas eu ON eu.tarefa = p.tarefa AND eu.usuario = %s "
            "JOIN usuarios u ON u.id = p.usuario ORDER BY p.tarefa, lower(u.nome) LIMIT %s",
            [usuario["id"], usuario["id"], MAX_LINHAS])]

    def _subtarefas(self, con, usuario, ids) -> list[tuple]:
        saida = []
        for (id_, tarefa, titulo, descricao, responsavel, minha, inicio, prazo, hora, automatica, iniciada, concluida,
             por, criador, criada) in con.execute(
                "SELECT s.id, s.tarefa, s.titulo, s.descricao, r.nome, s.responsavel = %s, s.inicio, s.prazo, s.hora, "
                "s.automatica, s.iniciada_em, s.concluida_em, c.nome, k.nome, s.criada_em FROM agenda_subtarefas s "
                "JOIN agenda_tarefa_pessoas eu ON eu.tarefa = s.tarefa AND eu.usuario = %s "
                "JOIN usuarios r ON r.id = s.responsavel LEFT JOIN usuarios c ON c.id = s.concluida_por "
                "LEFT JOIN usuarios k ON k.id = s.criada_por ORDER BY s.prazo, s.id LIMIT %s",
                [usuario["id"], usuario["id"], MAX_LINHAS]):
            vence, atrasada = self._atrasada(prazo, hora, concluida)
            saida.append((id_, tarefa, titulo, descricao, responsavel, minha, _d(inicio), _d(prazo), _h(hora), vence,
                          atrasada, automatica, _ts(iniciada), _ts(concluida), por, criador, _ts(criada)))
        return saida

    def _justificativas(self, con, usuario, ids) -> list[tuple]:
        return [(tarefa, sub, quem, _d(prazo), _h(hora), texto, _ts(criada))
                for tarefa, sub, quem, prazo, hora, texto, criada in con.execute(
                    "SELECT j.tarefa, j.subtarefa, u.nome, j.prazo, j.hora, j.texto, j.criada_em "
                    "FROM agenda_justificativas j "
                    "JOIN agenda_tarefa_pessoas eu ON eu.tarefa = j.tarefa AND eu.usuario = %s "
                    "LEFT JOIN usuarios u ON u.id = j.usuario ORDER BY j.criada_em, j.id LIMIT %s",
                    [usuario["id"], MAX_LINHAS])]

    def _avisos(self, con, usuario, ids) -> list[tuple]:
        return [(tipo, texto, autor, _ts(criada), lida, tarefa, sub)
                for tipo, texto, autor, criada, lida, tarefa, sub in con.execute(
                    "SELECT n.tipo, n.texto, a.nome, n.criada_em, n.lida_em IS NOT NULL, n.tarefa, n.subtarefa "
                    "FROM notificacoes n LEFT JOIN usuarios a ON a.id = n.autor "
                    "WHERE n.usuario = %s AND n.excluida_em IS NULL ORDER BY n.criada_em DESC, n.id DESC LIMIT %s",
                    [usuario["id"], MAX_AVISOS])]

    # --- crédito ---------------------------------------------------------------------------------
    @staticmethod
    def _capas_visiveis(usuario, ids) -> tuple[str, list]:
        """O corte de CapasCredito.listar: sem as excluídas e as versões substituídas; com acesso só a alguns
        vendedores, as deles e as que a pessoa registrou."""
        onde = "c.excluida_em IS NULL AND c.substituida_em IS NULL"
        if ids is None:
            return onde, []
        return onde + " AND (c.id_vendedor = ANY(%s) OR c.feita_por = %s)", [sorted(ids), usuario["id"]]

    def _capas(self, con, usuario, ids) -> list[tuple]:
        ids = ids()
        onde, params = self._capas_visiveis(usuario, ids)
        return [(id_, tipo, cliente_id, cnpj, cliente, razao, vendedor_id, vendedor, porte, pontos, faixa, _n(sugerido),
                 _n(maximo), _n(antes), prazo_antes, _n(concedido), prazo, obs, justificativa, _j(respostas),
                 _j(indicacao), bloqueio, _ts(feita), feita_por, _ts(editada), editada_por, serasa, score, _ts(emitido))
                for (id_, tipo, cliente_id, cnpj, cliente, razao, vendedor_id, vendedor, porte, pontos, faixa, sugerido,
                     maximo, antes, prazo_antes, concedido, prazo, obs, justificativa, respostas, indicacao, bloqueio,
                     feita, feita_por, editada, editada_por, serasa, score, emitido) in con.execute(
                    "SELECT c.id, c.tipo, c.id_cliente, c.cnpj, c.cliente, c.razao_social, c.id_vendedor, c.vendedor, "
                    "c.porte, c.pontos, c.faixa, c.limite_sugerido, c.limite_maximo, c.limite_antes, c.prazo_antes, "
                    "c.limite_concedido, c.prazo_concedido, c.observacoes, c.justificativa, c.respostas, c.indicacao, "
                    "c.bloqueio, c.feita_em, c.feita_por_nome, c.editada_em, c.editada_por_nome, c.serasa_id, s.score, "
                    "s.emitido_em FROM credito_capas c JOIN credito_serasa s ON s.id = c.serasa_id "
                    f"WHERE {onde} ORDER BY c.id DESC LIMIT %s", [*params, MAX_LINHAS])]

    def _serasa(self, con, usuario, ids) -> list[tuple]:
        """Os envios não excluídos: os dos clientes dos vendedores do acesso e os das capas que a pessoa vê (o do
        cadastro novo não tem código de cliente)."""
        ids = ids()
        onde, params = self._capas_visiveis(usuario, ids)
        linhas = con.execute(
            "SELECT s.id, s.id_cliente, s.cliente, s.cnpj, s.razao_social, s.emitido_em, s.fundacao, s.score, s.dados, "
            "s.enviado_em, s.enviado_por_nome, "
            f"s.id IN (SELECT c.serasa_id FROM credito_capas c WHERE {onde}) "
            "FROM credito_serasa s WHERE s.excluido_em IS NULL ORDER BY s.id DESC LIMIT %s",
            [*params, MAX_LINHAS]).fetchall()
        do_acesso = self._clientes_do_acesso([r[1] for r in linhas], ids)
        return [(id_, cliente_id, cliente, cnpj, razao, _ts(emitido), _d(fundacao), score, _j(dados), _ts(enviado), por)
                for id_, cliente_id, cliente, cnpj, razao, emitido, fundacao, score, dados, enviado, por, de_capa
                in linhas if do_acesso is None or de_capa or cliente_id in do_acesso]

    def _reanalises(self, con, usuario, ids) -> list[tuple]:
        ids = ids()
        linhas = con.execute(
            "SELECT id, id_cliente, cliente, limite_antes, prazo_antes, limite_pedido, limite_liberado, prazo_liberado, "
            "justificativa, parecer, parecer_liberado, limite_sugerido, dados_ate, retrato, feita_em, feita_por_nome, "
            "bloqueio FROM credito_reanalises WHERE excluida_em IS NULL ORDER BY id DESC LIMIT %s",
            [MAX_LINHAS]).fetchall()
        do_acesso = self._clientes_do_acesso([r[1] for r in linhas], ids)
        return [(id_, cliente_id, cliente, _n(antes), prazo_antes, _n(pedido), _n(liberado), prazo, justificativa,
                 parecer, parecer_liberado, _n(sugerido), _ts(dados_ate), _j(retrato), _ts(feita), por, bloqueio)
                for (id_, cliente_id, cliente, antes, prazo_antes, pedido, liberado, prazo, justificativa, parecer,
                     parecer_liberado, sugerido, dados_ate, retrato, feita, por, bloqueio) in linhas
                if do_acesso is None or cliente_id in do_acesso]

    def _avalistas(self, con, usuario, ids) -> list[tuple]:
        """Todos os contratos não excluídos, como na página. O CPF de quem garante e os dados digitados não entram."""
        return [(id_, tipo, cliente_id, compradora, cnpj, garantidor, doc if doc and len(doc) == 14 else None,
                 _ts(feito), feito_por, _ts(editado), editado_por)
                for id_, tipo, cliente_id, compradora, cnpj, garantidor, doc, feito, feito_por, editado, editado_por
                in con.execute(
                    "SELECT id, tipo, id_cliente, compradora, compradora_cnpj, garantidor, garantidor_doc, feito_em, "
                    "feito_por_nome, editado_em, editado_por_nome FROM credito_avalistas WHERE excluido_em IS NULL "
                    "ORDER BY id DESC LIMIT %s", [MAX_LINHAS])]

    # --- Manejo da Base --------------------------------------------------------------------------
    def _manejo(self, con, usuario, ids) -> list[tuple]:
        """As sugestões dos vendedores do acesso (Manejo._linhas: o mesmo corte da página), de todos os meses, também
        as que saíram sozinhas (a página só mostra essas no histórico do cliente)."""
        hoje, saida = self.manejo._hoje(), []
        for r in Manejo._linhas(con, "TRUE", [], ids())[-MAX_LINHAS:]:
            (id_, mes, cliente_id, cliente, lista, vendedor_id, vendedor, vendedor_entrada, entrou, _retrato, fatos,
             encerrada, motivo, prazo) = r[:14]
            resposta, veredito = _evento(r[14:20]), _evento(r[20:26])
            fatos = fatos or {}
            saida.append((
                id_, _d(mes), _d(prazo), lista, Manejo._situacao(motivo, resposta, veredito, hoje, prazo), cliente_id,
                cliente, vendedor_id, vendedor, vendedor_entrada, _d(entrou), fatos.get("dias_sem_compra"),
                fatos.get("ultima_compra"), _j(fatos),
                resposta and resposta["decisao"], resposta and resposta["texto"], resposta and resposta["por"],
                resposta and resposta["em"].replace("T", " "), resposta and resposta["fora_do_prazo"],
                veredito and veredito["decisao"], veredito and veredito["texto"], veredito and veredito["por"],
                veredito and veredito["em"].replace("T", " "), _d(encerrada), motivo))
        return saida

    def _manejo_eventos(self, con, usuario, ids) -> list[tuple]:
        onde, params = self._dos_vendedores("s.id_vendedor", ids())
        return [(sugestao, tipo, decisao, texto, por or "usuário excluído", _ts(em), fora)
                for sugestao, tipo, decisao, texto, por, em, fora in con.execute(
                    "SELECT e.sugestao, e.tipo, e.decisao, e.texto, e.criado_por_nome, e.criado_em, "
                    "COALESCE((e.retrato->>'fora_do_prazo')::boolean, false) FROM manejo_eventos e "
                    f"JOIN manejo_sugestoes s ON s.id = e.sugestao WHERE {onde} ORDER BY e.id LIMIT %s",
                    [*params, MAX_LINHAS])]

    # --- Gestão ----------------------------------------------------------------------------------
    def _observacoes(self, con, usuario, ids) -> list[tuple]:
        onde, params = self._dos_vendedores("id_vendedor", ids())
        return [(vendedor, texto, _ts(criada), por) for vendedor, texto, criada, por in con.execute(
            "SELECT id_vendedor, texto, criada_em, criada_por_nome FROM gestao_eventos "
            f"WHERE tipo = 'nota' AND {onde} ORDER BY criada_em, id LIMIT %s", [*params, MAX_LINHAS])]

    def _areas(self, con, usuario, ids) -> list[tuple]:
        return [(area, nome, ", ".join(DIAS_ISO.get(d, str(d)) for d in sorted(dias or [])), _ts(em), por)
                for area, nome, dias, em, por in con.execute(
                    "SELECT id_area, nome, dias, atualizada_em, atualizada_por_nome FROM areas_atendimento "
                    "ORDER BY nome, id_area LIMIT %s", [MAX_LINHAS])]

    def _areas_faturamento(self, con, usuario, ids) -> list[tuple]:
        return [(area, nome, ", ".join(DIAS_ISO.get(d, str(d)) for d in sorted(dias or [])), ref is not None, _d(ref),
                 _ts(em), por)
                for area, nome, dias, ref, em, por in con.execute(
                    "SELECT id_area, nome, dias, quinzenal, atualizada_em, atualizada_por_nome FROM areas_faturamento "
                    "ORDER BY nome, id_area LIMIT %s", [MAX_LINHAS])]

    # --- só o administrador ----------------------------------------------------------------------
    def _metas_aprovadas(self, con, usuario, ids) -> list[tuple]:
        return [(_d(mes), vendedor_id, vendedor, estado, vigor, aprovada, _n(fat), _n(mus), _n(out), cli, _n(sug_fat),
                 _n(sug_mus), carteira, _d(dia), _j(produtos), _ts(em), por)
                for (mes, vendedor_id, vendedor, estado, vigor, aprovada, fat, mus, out, cli, sug_fat, sug_mus, carteira,
                     dia, produtos, em, por) in con.execute(
                    "SELECT mes, id_vendedor, vendedor, estado, "
                    "id = max(id) OVER (PARTITION BY mes, id_vendedor), aprovada, meta_fat, meta_mus, meta_out, "
                    "meta_cli, sugerida_fat, sugerida_mus, clientes_carteira, clientes_dia, produtos, salva_em, "
                    "salva_por_nome FROM metas_aprovadas ORDER BY mes DESC, id_vendedor, id DESC LIMIT %s",
                    [MAX_LINHAS])]

    def _ajustes(self, con, usuario, ids) -> list[tuple]:
        return [(_d(mes), vendedor, area, produto, _n(volume), _ts(em), por)
                for mes, vendedor, area, produto, volume, em, por in con.execute(
                    "SELECT mes, id_vendedor, id_area, id_produto, meta_volume, salva_em, salva_por_nome "
                    "FROM sugestao_ajustes ORDER BY mes DESC, id_vendedor, id_area, id_produto LIMIT %s", [MAX_LINHAS])]

    def _usuarios(self, con, usuario, ids) -> list[tuple]:
        """A lista da tela Usuários (Usuarios.listar: sem a senha nem o contador de sessão)."""
        saida = []
        for u in self.usuarios.listar():
            admin = u["papel"] == "admin"
            escopo, premiacoes, manejo = u.get("escopo") or {}, u.get("premiacoes") or {}, u.get("manejo") or {}
            saida.append((
                u["login"], u["nome"], u["papel"], u["ativo"],
                "todas" if admin else ", ".join(PAGINAS.get(p, p) for p in u.get("paginas") or []),
                "todas" if admin else _lista(u.get("visoes") or []),
                "todos" if admin else escopo.get("modo") or "nenhum",
                None if admin else _lista(escopo.get("equipes")), None if admin else _j(escopo.get("vendedores")),
                "todas" if admin else _lista(premiacoes.get("abas") or []),
                "todos" if admin else _lista(premiacoes.get("supervisores") or []),
                None if admin else bool(manejo.get("justifica")), _ts(u.get("criado_em")), _ts(u.get("ultimo_acesso"))))
        return saida

    def _regras(self, con, usuario, ids) -> list[tuple]:
        """As versões de cada regra; o conteúdo, só da versão em vigor (as antigas dizem quem mudou e quando)."""
        return [(id_, nome, atual, _ts(em), por, _j(dados) if atual and nome not in REGRAS_SEM_DADOS else None)
                for id_, nome, atual, em, por, dados in con.execute(
                    "SELECT id, nome, id = max(id) OVER (PARTITION BY nome), salva_em, salva_por_nome, dados "
                    "FROM regras ORDER BY nome, id DESC LIMIT %s", [MAX_LINHAS])]

    def _uso(self, con, usuario, ids) -> list[tuple]:
        return [(_ts(quando), nome, login, pergunta, _n(custo), _n(segundos), consultas, chamadas, entrada, saida,
                 modelo, erro, aviso)
                for (quando, nome, login, pergunta, custo, segundos, consultas, chamadas, entrada, saida, modelo, erro,
                     aviso) in con.execute(
                    "SELECT quando, nome, login, left(pergunta, %s), custo, segundos, jsonb_array_length(passos), "
                    "chamadas, entrada, saida, modelo, erro, aviso FROM assistente_perguntas "
                    "WHERE quando >= now() - make_interval(days => %s) ORDER BY quando DESC LIMIT %s",
                    [MAX_PERGUNTA, DIAS_USO, MAX_USO])]
