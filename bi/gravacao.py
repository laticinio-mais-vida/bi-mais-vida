"""Gravação no ERP (página Reavaliação de Crédito): o limite e o prazo liberados vão para o cadastro do ERP pelo painel.

Para que serve: antes, a pessoa registrava a decisão de crédito no painel e depois digitava o limite e o prazo no ERP.
Agora, quem tem a permissão manda gravar pelo painel. É a única coisa que o painel muda no ERP: o limite de crédito e o
prazo do cadastro de um cliente.

Os botões: no formulário da reanálise, quem pode gravar tem "Registrar reanálise e gravar no ERP", que registra e já
pede a gravação do que foi liberado; para essas pessoas não há botão que só registra. Quem não pode gravar tem só o
"Registrar reanálise". Com o coletor sem sinal ou a gravação desligada nele, o botão de registrar e gravar fica
desligado, com o motivo embaixo. Se a gravação não puder ser pedida depois do clique (prazo sem número no ERP, o
cadastro mudou enquanto a pessoa conferia), a reanálise fica registrada do mesmo jeito e a página diz o motivo. Na
parte "Reanálises deste cliente", o botão "Gravar no ERP" grava a decisão mais recente quando ela ainda não está no
cadastro: serve para a capa de análise, para a reanálise registrada por quem não pode gravar e para pedir de novo
depois de uma gravação que não deu.

Quem pode: as pessoas que o administrador marcar em Configurar (regras do crédito, "Quem pode gravar no ERP"), entre
as que têm a página Reavaliação de Crédito. Ninguém vem marcado, nem o administrador (ele pode marcar a si mesmo). Quem
perde a página perde a gravação. Quem não pode continua vendo a situação do cadastro, sem o botão.

O que é gravado: a decisão mais recente do cliente, sem as excluídas: a última reanálise pelo parecer ou a última capa
de análise de crédito (a de reanálise dele ou a de cadastro novo com o CNPJ dele), a que tiver a data de registro mais
nova. Vão o limite liberado (0 corta o crédito) e o prazo liberado. Uma decisão antiga não é gravada: para voltar a um
valor anterior, registra-se uma decisão nova. Não há teto de valor nem de quantidade.

O pedido: ao clicar, a página mostra como o cadastro está e como vai ficar e pede confirmação. O site guarda o pedido
(tabela credito_gravacoes: quem pediu, quando, o cadastro de antes e o que vai ser gravado) e o entrega ao coletor em
até 20 segundos, na resposta do sinal dele. Há um pedido em andamento por cliente de cada vez. O site não manda
comando ao banco do ERP: manda só esses campos, assinados, e o coletor tem uma única instrução de gravação.

O que o coletor confere: ele relê o cadastro no ERP naquele instante. Só grava se o cadastro ainda está com o limite e
o prazo que a pessoa viu ao pedir, e se o prazo novo existe e está ativo no ERP. Depois de gravar, relê e confirma. Se
o cadastro já está com os valores novos, não grava e responde que já estava (conta como feito).

Quando não grava: em quatro casos, e a página diz qual.
- O cadastro mudou no ERP depois da última leitura: o pedido é recusado, a página mostra como o cadastro está agora e a
  pessoa pode pedir de novo sabendo disso.
- O cadastro do cliente está em uso no ERP naquele instante (o ERP regrava a linha do cliente a cada título criado ou
  recebido): o coletor desiste sem gravar e tenta de novo a cada sinal.
- O coletor não atende em 3 minutos (parado, sem internet, banco do ERP fora do ar ou cadastro em uso o tempo todo): o
  pedido expira e nada foi gravado.
- A gravação está desligada no coletor (o padrão dele) ou o coletor está sem dar sinal há mais de 2 minutos: o botão
  não aceita o pedido e diz por quê.

Situação no ERP: a página compara a decisão mais recente com o que se sabe do cadastro: a última leitura do ERP ou, se
for mais nova que ela, a resposta do coletor a um pedido. Igual: o cadastro já está com o limite e o prazo. Gravado
pelo painel depois da última leitura: gravado, e a próxima leitura confirma. Diferente: mostra os dois e, para quem
pode, o botão. Se o painel gravou e uma leitura posterior traz outro valor, alguém mudou no ERP depois: a página
avisa. O prazo é comparado pelo nome.

O que o painel não muda: bloqueio, dados do cadastro, vendedor, pedidos e títulos; não cria nem inativa cliente. O ERP
não guarda quem mudou um limite: o registro de quem pediu cada gravação, com o antes e o depois, fica no painel.

Nomes de prazo repetidos: o cadastro do ERP guarda o número do prazo, e a decisão guarda o nome. Quando há mais de um
prazo ativo com o mesmo nome no ERP, vale o que mais clientes têm no cadastro; em caso de empate o painel não escolhe,
e a mudança é feita pelo ERP.

Notas técnicas: tabela credito_gravacoes (migração 054), uma linha por pedido, nunca apagada. A ordem que vai ao
coletor é montada e assinada em bi/ordem_gravacao.py; o coletor atende em bi/fb_gravacao.py. O resultado só vale para
o pedido com o mesmo número e a mesma hora. O estado do coletor (ligado, gravação ligada) fica só na memória e volta em
até 20 segundos depois de reiniciar o site. A permissão fica em ConfigCredito (bi/reanalise.py), chave gravar_erp.
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import threading

from .acesso import paginas_permitidas
from .banco import hora
from .credito import SEM_NUMERO_DOS_PRAZOS
from .ordem_gravacao import MAX_POR_VEZ, TIPOS, OrdemInvalida, montar, nome_prazo

log = logging.getLogger("bi.gravacao")

AVISO_PC = "A gravação no ERP é pedida no site (bi.maisvida.cloud): neste computador a página só mostra o cadastro."
SEM_SINAL = 120       # segundos sem sinal para o coletor contar como parado (o mesmo de bi/sincronizacao.py)
EXPIRA = 3 * 60       # segundos para o coletor atender o pedido
TRAVA = 54            # pg_advisory_xact_lock(TRAVA, cliente): dois pedidos do mesmo cliente, um de cada vez
TOLERANCIA = 0.005    # R$
RESULTADOS = ("gravado", "ja_estava", "recusado", "falhou", "ocupado")
NAO_ATENDIDO = "o coletor não atendeu o pedido em 3 minutos; nada foi gravado"
SEM_PERMISSAO = ("seu acesso não inclui gravar o limite e o prazo no ERP (o administrador escolhe quem pode em "
                 "Configurar, na página de crédito)")
MUDOU = "os dados mudaram enquanto você conferia: veja de novo como o cadastro está e peça outra vez"
CAMPOS = ("id", "id_cliente", "origem", "id_origem", "limite_antes", "id_prazo_antes", "prazo_antes", "limite_novo",
          "id_prazo_novo", "prazo_novo", "situacao", "pedido_em", "pedido_por_nome", "tentativas", "resolvido_em",
          "gravado_em", "limite_lido", "id_prazo_lido", "prazo_lido", "codigo", "erro")
_VALORES = ("limite_antes", "limite_novo", "limite_lido")


def _texto(valor, tamanho: int) -> str | None:
    return (" ".join(str(valor).split())[:tamanho] or None) if valor is not None else None


def validar_do_sinal(g) -> dict | None:
    """O que o sinal do coletor conta da gravação, com cada valor conferido: {"ligada", "tipos", "resultados"}. None: um
    coletor que não grava (com o código anterior). tipos: os tipos de ordem que ele sabe atender (o coletor de antes da
    troca de setor não conta: só o limite e o prazo). O resultado de uma ordem de setor (bi/gravacao_setor.py) traz
    também setor_lido e setor_lido_nome. Nada daqui vira comando: são só o resultado de pedidos que o site fez."""
    if not isinstance(g, dict):
        return None
    resultados = []
    for r in (g.get("resultados") if isinstance(g.get("resultados"), list) else [])[:50]:
        if not isinstance(r, dict) or r.get("resultado") not in RESULTADOS:
            continue
        id_, pedida, limite, prazo = r.get("id"), r.get("pedida_em"), r.get("limite_lido"), r.get("prazo_lido")
        if any(isinstance(v, bool) or not isinstance(v, int) or v <= 0 for v in (id_, pedida)):
            continue
        try:
            em = dt.datetime.fromisoformat(str(r.get("em"))[:19])
        except ValueError:
            continue
        if isinstance(limite, bool) or not isinstance(limite, (int, float)) or not math.isfinite(limite) or limite < 0:
            limite = None
        if isinstance(prazo, bool) or not isinstance(prazo, int) or prazo < 0:
            prazo = None
        setor = r.get("setor_lido")
        if isinstance(setor, bool) or not isinstance(setor, int) or setor < 0:
            setor = None
        resultados.append({"id": id_, "pedida_em": pedida, "resultado": r["resultado"], "em": em,
                           "codigo": _texto(r.get("codigo"), 20), "motivo": _texto(r.get("motivo"), 400),
                           "limite_lido": limite, "prazo_lido": prazo,
                           "prazo_lido_nome": _texto(r.get("prazo_lido_nome"), 100), "setor_lido": setor,
                           "setor_lido_nome": _texto(r.get("setor_lido_nome"), 100)})
    tipos = g.get("tipos") if isinstance(g.get("tipos"), list) else ["limite_prazo"]
    return {"ligada": g.get("ligada") is True, "resultados": resultados,
            "tipos": sorted({x for x in tipos[:10] if isinstance(x, str) and x in TIPOS})}


def _linha(r) -> dict:
    d = dict(zip(CAMPOS, r))
    for k in _VALORES:
        d[k] = None if d[k] is None else float(d[k])
    return d


def _mesmo(limite_a, prazo_a, limite_b, prazo_b) -> bool:
    """O mesmo limite (até meio centavo) e o mesmo prazo, pelo nome."""
    return abs((limite_a or 0) - (limite_b or 0)) < TOLERANCIA and nome_prazo(prazo_a) == nome_prazo(prazo_b)


class GravacoesNoERP:
    """Os pedidos de gravação do limite e do prazo no ERP. chave: a do envio dos dados ([publicacao] chave), que assina
    as ordens; ativo: o site (no PC a página só avisa); agora: o relógio (os testes trocam). reanalises: quem lista as
    decisões do cliente (bi/reanalise.py Reanalises), ligado depois de criar os dois."""

    def __init__(self, banco, credito, config, chave: str, ativo: bool, agora=None):
        self.banco, self.credito, self.config, self.chave, self.ativo = banco, credito, config, chave, ativo
        self.reanalises = None
        self.liberacoes = None  # as liberações temporárias (bi/liberacao.py), ligadas depois de criar os dois
        self._agora = agora or (lambda: dt.datetime.now().astimezone())
        self._trava = threading.Lock()
        self._coletor: dict | None = None  # o último sinal: {"em", "ligada"} (ligada None = coletor que não grava)

    # --- quem pode ---------------------------------------------------------------------------------------------------
    def pode(self, usuario: dict) -> bool:
        """A pessoa tem a página de crédito e o administrador a marcou em Configurar."""
        if not self.ativo or "credito" not in paginas_permitidas(usuario):
            return False
        return usuario["id"] in self.config.atual().get("gravar_erp", [])

    # --- o coletor ---------------------------------------------------------------------------------------------------
    def _sem_coletor(self) -> str | None:
        """Por que o coletor não pode atender um pedido agora (None = pode)."""
        with self._trava:
            c = self._coletor
        if c is None:
            return "o coletor ainda não deu sinal ao site (depois de o site reiniciar, ele volta em até 20 segundos)"
        if (self._agora() - c["em"]).total_seconds() > SEM_SINAL:
            return f"o coletor não dá sinal desde {c['em'].astimezone():%d/%m às %H:%M}"
        if c["ligada"] is None:
            return "o coletor ainda não está preparado para gravar no ERP (falta atualizar o programa dele)"
        if not c["ligada"]:
            return "a gravação no ERP está desligada no coletor"
        return None

    def _indisponivel(self) -> str | None:
        """Por que nenhuma gravação pode ser pedida agora, seja qual for o cliente (None = pode): os dados ainda não
        trazem o número dos prazos, ou o coletor não pode atender."""
        cache = self.credito.cache
        if not cache.pronto() or cache.sem_prazos:
            return SEM_NUMERO_DOS_PRAZOS
        return self._sem_coletor()

    def do_sinal(self, con, g: dict | None) -> list[dict]:
        """A cada sinal do coletor (bi/sincronizacao.py, na transação dele): guarda o estado, aplica os resultados que
        ele conta, expira os pedidos que ninguém atendeu e devolve as ordens, assinadas, dos que estão esperando."""
        agora = self._agora()
        with self._trava:
            self._coletor = {"em": agora, "ligada": None if g is None else g["ligada"]}
        for r in reversed(g["resultados"]) if g else ():  # do mais antigo para o mais novo
            self._resultado(con, r, agora)
        self._expirar(con, agora)
        if self.liberacoes is not None:  # as liberações temporárias: o que deu cada pedido delas, e as voltas que venceram
            self.liberacoes.acertar(con, agora, pedir_voltas=bool(g and g["ligada"]))
        ordens = []
        for id_, cliente, limite_antes, prazo_antes, limite, prazo, nome, pedido_em in con.execute(
                "SELECT id, id_cliente, limite_antes, id_prazo_antes, limite_novo, id_prazo_novo, prazo_novo, pedido_em "
                "FROM credito_gravacoes WHERE situacao = 'aguardando' ORDER BY id LIMIT %s", [MAX_POR_VEZ]).fetchall():
            try:
                ordens.append(montar(self.chave, id_, cliente, float(limite_antes), prazo_antes, float(limite), prazo,
                                     nome, pedida_em=pedido_em.timestamp()))
            except OrdemInvalida as e:  # não devia acontecer: o pedido é conferido ao nascer
                con.execute("UPDATE credito_gravacoes SET situacao = 'falhou', resolvido_em = %s, erro = %s "
                            "WHERE id = %s", [agora, f"o site não conseguiu montar a ordem: {e}"[:500], id_])
        return ordens

    @staticmethod
    def _resultado(con, r: dict, agora: dt.datetime) -> None:
        """Um resultado contado pelo coletor. Só vale para o pedido com o mesmo número e a mesma hora, e o coletor repete
        os últimos em todo sinal: aplicar duas vezes não muda nada. O resultado que chega depois de o site ter desistido
        (expirado) vale: o que conta é o que aconteceu no ERP."""
        do_pedido = "id = %s AND floor(extract(epoch FROM pedido_em))::bigint = %s"
        if r["resultado"] == "ocupado":  # tentou e não gravou: segue esperando a próxima tentativa
            con.execute(f"UPDATE credito_gravacoes SET tentativas = tentativas + 1, tentativa_em = %s, erro = %s "
                        f"WHERE {do_pedido} AND situacao = 'aguardando' AND tentativa_em IS DISTINCT FROM %s",
                        [r["em"], r["motivo"], r["id"], r["pedida_em"], r["em"]])
            return
        feito = r["resultado"] in ("gravado", "ja_estava")
        mudou = con.execute(
            f"UPDATE credito_gravacoes SET situacao = %s, resolvido_em = %s, gravado_em = %s, limite_lido = %s, "
            f"id_prazo_lido = %s, prazo_lido = %s, codigo = %s, erro = %s WHERE {do_pedido} "
            f"AND situacao IN ('aguardando', 'expirado') RETURNING id_cliente",
            [r["resultado"], agora, r["em"], r["limite_lido"], r["prazo_lido"], r["prazo_lido_nome"],
             None if feito else r["codigo"], None if feito else (r["motivo"] or "o coletor não disse o motivo"),
             r["id"], r["pedida_em"]]).fetchone()
        if mudou:
            log.info("gravação no ERP %s (cliente %s): %s%s", r["id"], mudou[0], r["resultado"],
                     "" if feito else f" - {r['motivo']}")

    @staticmethod
    def _expirar(con, agora: dt.datetime) -> None:
        con.execute("UPDATE credito_gravacoes SET situacao = 'expirado', resolvido_em = %s, erro = CASE WHEN tentativas > 0 "
                    "THEN left(COALESCE(erro, %s) || %s, 500) ELSE %s END WHERE situacao = 'aguardando' AND pedido_em < %s",
                    [agora, "o coletor não conseguiu gravar", " (em todas as tentativas, por 3 minutos); nada foi gravado",
                     NAO_ATENDIDO, agora - dt.timedelta(seconds=EXPIRA)])

    # --- a página ----------------------------------------------------------------------------------------------------
    @staticmethod
    def _decisao(reanalises: list[dict], capas: list[dict]) -> dict | None:
        """A decisão mais recente do cliente, entre as reanálises pelo parecer e as capas (as duas listas no formato da
        página): a de data de registro mais nova."""
        todas = [{"origem": "reanalise", "id": x["id"], "limite": x["limite_liberado"], "prazo": x["prazo_liberado"],
                  "feita_em": x["feita_em"], "feita_por": x["feita_por"]} for x in reanalises[:1]]
        todas += [{"origem": "capa", "id": x["id"], "limite": x["limite_concedido"], "prazo": x["prazo_concedido"],
                   "feita_em": x["feita_em"], "feita_por": x["feita_por"]} for x in capas]
        return max(todas, key=lambda d: (d["feita_em"], d["origem"] == "reanalise")) if todas else None

    @staticmethod
    def _ultimo(con, cliente: int) -> dict | None:
        """O último pedido de gravação do cliente (de qualquer origem)."""
        linha = con.execute(f"SELECT {', '.join(CAMPOS)} FROM credito_gravacoes WHERE id_cliente = %s "
                            "ORDER BY id DESC LIMIT 1", [cliente]).fetchone()
        return _linha(linha) if linha else None

    @staticmethod
    def _ultima_resposta(con, cliente: int) -> dict | None:
        """O último pedido do cliente em que o coletor disse como o cadastro ficou ou estava: o que ele gravou, ou o que
        achou ao recusar. O pedido que expirou ou falhou não conta: não diz nada do cadastro, e o que vale continua
        sendo a resposta anterior."""
        linha = con.execute(
            f"SELECT {', '.join(CAMPOS)} FROM credito_gravacoes WHERE id_cliente = %s AND gravado_em IS NOT NULL AND "
            "(situacao IN ('gravado', 'ja_estava') OR (situacao = 'recusado' AND limite_lido IS NOT NULL)) "
            "ORDER BY gravado_em DESC, id DESC LIMIT 1", [cliente]).fetchone()
        return _linha(linha) if linha else None

    def _lido_em(self) -> dt.datetime | None:
        """Quando o ERP foi lido para os dados de agora (o começo da leitura, no relógio do coletor)."""
        info = self.credito.cache.info
        try:
            return dt.datetime.fromisoformat(info.get("banco_copia") or info.get("extraido_em") or "")
        except ValueError:
            return None

    def _erp(self, cliente: int, cadastro: dict, resposta: dict | None) -> dict:
        """O que se sabe do cadastro do ERP agora: o da última leitura ou, se for mais nova que ela, a última resposta
        do coletor sobre este cliente (_ultima_resposta: o que ele gravou, ou o que achou ao recusar)."""
        lido_em = self._lido_em()
        erp = {"limite": cadastro["limite"], "prazo": cadastro["prazo"], "id_prazo": self.credito.numero_do_prazo(cliente),
               "fonte": "leitura", "em": lido_em.isoformat(timespec="minutes") if lido_em else None}
        if not resposta or not resposta["gravado_em"] or (lido_em and resposta["gravado_em"] < lido_em):
            return erp
        # resposta: o que o coletor respondeu (gravado, ja_estava ou recusado); por: quem tinha pedido
        do_coletor = {"fonte": "coletor", "em": resposta["gravado_em"].isoformat(timespec="seconds"),
                      "resposta": resposta["situacao"], "por": resposta["pedido_por_nome"] or "usuário excluído"}
        if resposta["situacao"] in ("gravado", "ja_estava"):
            return {"limite": resposta["limite_novo"], "prazo": resposta["prazo_novo"], "id_prazo": resposta["id_prazo_novo"],
                    **do_coletor}
        if resposta["situacao"] == "recusado" and resposta["limite_lido"] is not None:
            return {"limite": resposta["limite_lido"], "prazo": resposta["prazo_lido"],
                    "id_prazo": resposta["id_prazo_lido"] or 0, **do_coletor}
        return erp

    def para_a_pagina(self, cliente: int, usuario: dict, reanalises: list[dict], capas: list[dict],
                      cadastro: dict) -> dict:
        """O que a página mostra da gravação no ERP: a decisão mais recente, como o cadastro está, a situação (igual,
        diferente ou gravando), o último pedido e, para quem pode pedir, por que não dá agora: motivo (desta decisão)
        e indisponivel (de qualquer gravação, para o botão do formulário da reanálise); None = dá.
        reanalises e capas: as do cliente, no formato da página; cadastro: Credito.cadastro."""
        pode = self.pode(usuario)
        decisao = self._decisao(reanalises, capas)
        with self.banco.conexao() as con:
            self._expirar(con, self._agora())
            if self.liberacoes is not None:  # o que deu cada pedido das liberações (as voltas são pedidas só no sinal)
                self.liberacoes.acertar(con, self._agora(), pedir_voltas=False)
            ultimo, resposta = self._ultimo(con, cliente), self._ultima_resposta(con, cliente)
            gravada = None
            if decisao:  # a última vez que o painel gravou esta decisão
                gravada = con.execute(
                    "SELECT gravado_em, pedido_por_nome FROM credito_gravacoes WHERE id_cliente = %s AND origem = %s "
                    "AND id_origem = %s AND situacao = 'gravado' ORDER BY id DESC LIMIT 1",
                    [cliente, decisao["origem"], decisao["id"]]).fetchone()
        erp = self._erp(cliente, cadastro, resposta)
        saida = {"pode": pode, "decisao": decisao, "erp": erp, "situacao": None, "motivo": None, "ultimo": None,
                 "gravada": None, "desfeita": False, "indisponivel": self._indisponivel() if pode else None}
        if ultimo:
            saida["ultimo"] = {
                "id": ultimo["id"], "situacao": ultimo["situacao"], "pedido_em": hora(ultimo["pedido_em"]),
                "pedido_por": ultimo["pedido_por_nome"] or "usuário excluído", "tentativas": ultimo["tentativas"],
                "em": ultimo["gravado_em"].isoformat(timespec="seconds") if ultimo["gravado_em"] else None,
                "limite": ultimo["limite_novo"], "prazo": ultimo["prazo_novo"], "codigo": ultimo["codigo"],
                "erro": ultimo["erro"],
                "da_decisao": bool(decisao) and (ultimo["origem"], ultimo["id_origem"]) == (decisao["origem"], decisao["id"])}
        if not decisao:
            return saida
        if gravada:
            saida["gravada"] = {"em": gravada[0].isoformat(timespec="seconds") if gravada[0] else None,
                                "por": gravada[1] or "usuário excluído"}
        if ultimo and ultimo["situacao"] == "aguardando":
            saida["situacao"] = "gravando"
            return saida
        if _mesmo(erp["limite"], erp["prazo"], decisao["limite"], decisao["prazo"]):
            saida["situacao"] = "igual"
            return saida
        saida["situacao"] = "diferente"
        # o painel gravou esta decisão e uma leitura posterior trouxe outra coisa: mudaram no ERP depois
        saida["desfeita"] = bool(gravada) and erp["fonte"] == "leitura"
        if pode:
            numero, falta = self.credito.prazo_pelo_nome(decisao["prazo"])
            decisao["id_prazo"] = numero
            saida["motivo"] = falta or saida["indisponivel"]
        return saida

    # --- o pedido ----------------------------------------------------------------------------------------------------
    def pedir(self, usuario: dict, dados: dict) -> dict:
        """Pede a gravação da decisão mais recente do cliente: {cliente, origem, id (a decisão que a página mostrava),
        limite_visto, prazo_visto (o cadastro que a página mostrava: o limite e o nome do prazo)}. Sem a permissão ->
        PermissionError; decisão ou cadastro diferentes do que a página mostrava, coletor parado, gravação desligada,
        pedido já em andamento -> ValueError. Devolve a lista nova do cliente (Reanalises.listar)."""
        if not self.ativo:
            raise ValueError(AVISO_PC)
        if not self.pode(usuario):
            raise PermissionError(SEM_PERMISSAO)
        try:
            cliente = int(dados.get("cliente"))
        except (TypeError, ValueError):
            raise ValueError("escolha um cliente") from None
        lista = self.reanalises.listar(cliente, usuario)
        g = lista["gravacao"]
        decisao, erp = g["decisao"], g["erp"]
        if not decisao:
            raise ValueError("este cliente não tem decisão de crédito registrada para gravar")
        if (dados.get("origem"), dados.get("id")) != (decisao["origem"], decisao["id"]):
            raise ValueError(MUDOU)
        if g["situacao"] == "gravando":
            raise ValueError("já há uma gravação em andamento para este cliente")
        if g["situacao"] == "igual":
            raise ValueError("o cadastro do ERP já está com o limite e o prazo desta decisão")
        if g["motivo"]:
            raise ValueError(f"Não deu para pedir a gravação: {g['motivo']}.")
        try:
            visto = float(dados.get("limite_visto"))
        except (TypeError, ValueError):
            raise ValueError(MUDOU) from None
        if not _mesmo(visto, dados.get("prazo_visto"), erp["limite"], erp["prazo"]):
            raise ValueError(MUDOU)
        with self.banco.conexao() as con:
            con.execute("SELECT pg_advisory_xact_lock(%s::int, %s::int)", [TRAVA, cliente])
            id_ = self.inserir(con, cliente, lista["cadastro"]["nome"], decisao["origem"], decisao["id"], erp,
                               {"limite": decisao["limite"], "id_prazo": decisao["id_prazo"], "prazo": decisao["prazo"]},
                               usuario["id"], usuario["nome"])
        # com uma liberação temporária em aberto, ela acaba quando esta gravação for confirmada (bi/liberacao.py, acertar)
        log.info("%s pediu a gravação %s no ERP: cliente %s, limite %.2f -> %.2f, prazo %s -> %s", usuario["login"], id_,
                 cliente, erp["limite"], decisao["limite"], erp["prazo"] or "sem prazo", decisao["prazo"])
        return {"id": id_, **self.reanalises.listar(cliente, usuario)}

    def inserir(self, con, cliente: int, nome: str, origem: str, id_origem: int, antes: dict, novo: dict,
                id_usuario: int | None, nome_usuario: str) -> int:
        """Cria o pedido de gravação (na transação de quem chama): antes e novo são {limite, id_prazo, prazo}; antes é o
        cadastro que o coletor tem de achar para gravar. Um pedido por cliente de cada vez -> ValueError."""
        if con.execute("SELECT 1 FROM credito_gravacoes WHERE id_cliente = %s AND situacao = 'aguardando'",
                       [cliente]).fetchone():
            raise ValueError("já há uma gravação em andamento para este cliente")
        return con.execute(
            "INSERT INTO credito_gravacoes (id_cliente, cliente, origem, id_origem, limite_antes, id_prazo_antes, "
            "prazo_antes, limite_novo, id_prazo_novo, prazo_novo, pedido_em, pedido_por, pedido_por_nome) VALUES "
            "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, (SELECT id FROM usuarios WHERE id = %s), %s) RETURNING id",
            [cliente, nome, origem, id_origem, round(antes["limite"] or 0, 2), antes["id_prazo"] or 0, antes["prazo"],
             round(novo["limite"], 2), novo["id_prazo"], nome_prazo(novo["prazo"]), self._agora(), id_usuario,
             nome_usuario]).fetchone()[0]

    def depois_de_registrar(self, usuario: dict, registro: dict, dados: dict) -> dict:
        """"Registrar reanálise e gravar no ERP": logo depois de registrar (registro: o que Reanalises.registrar
        devolveu), pede a gravação dela. dados: o que a página mandou, com limite_visto e prazo_visto (o cadastro que
        ela mostrava). A reanálise já está registrada, então nada aqui levanta por causa da gravação: devolve o
        registro com a lista nova do cliente e, em "gravar", o que aconteceu: {"pedido": True}; {"pedido": False,
        "igual": True} (o cadastro já está com o liberado: nada a gravar); {"pedido": False, "ja_pedido": True} (o
        mesmo envio repetido); ou {"pedido": False, "motivo": por que não deu}."""
        g, cliente = registro.get("gravacao") or {}, registro["cadastro"]["id"]
        decisao, ultimo = g.get("decisao"), g.get("ultimo")
        if not decisao or (decisao["origem"], decisao["id"]) != ("reanalise", registro["id"]):
            return {**registro, "gravar": {"pedido": False, "motivo": "há uma decisão mais nova que esta reanálise"}}
        if ultimo and ultimo["da_decisao"] and ultimo["situacao"] in ("aguardando", "gravado", "ja_estava"):
            return {**registro, "gravar": {"pedido": False, "ja_pedido": True}}
        if g["situacao"] == "igual":
            # o cadastro já está com o liberado. Se é por causa de uma liberação temporária, ela vira definitiva: não volta.
            if self.liberacoes is not None and self.pode(usuario):
                with self.banco.conexao() as con:
                    self.liberacoes.encerrar_por_definitiva(con, cliente, self._agora(), virou=True)
                registro = {**registro, **{k: v for k, v in self.reanalises.listar(cliente, usuario).items() if k != "chave"}}
            return {**registro, "gravar": {"pedido": False, "igual": True}}
        try:
            novo = self.pedir(usuario, {"cliente": cliente, "origem": "reanalise", "id": registro["id"],
                                        "limite_visto": dados.get("limite_visto"), "prazo_visto": dados.get("prazo_visto")})
        except (ValueError, PermissionError) as e:
            return {**registro, "gravar": {"pedido": False, "motivo": str(e)}}
        # a lista nova (com o pedido em andamento) por cima da de antes; o id continua o da reanálise
        return {**registro, **{k: v for k, v in novo.items() if k != "id"}, "gravar": {"pedido": True, "id": novo["id"]}}
