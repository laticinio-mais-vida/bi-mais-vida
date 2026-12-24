"""Liberação temporária (página Reavaliação de Crédito): limite, prazo ou os dois liberados só para uma venda.

Para que serve: às vezes o crédito libera um limite maior ou um prazo diferente só para uma venda, e depois o cadastro
volta ao que era. Antes isso era feito à mão no ERP, duas vezes. Agora quem pode gravar no ERP registra a liberação
temporária no painel: ele grava o valor temporário no cadastro e, dois dias úteis depois, devolve o valor de antes sozinho.

Onde se pede: no formulário de registro da reanálise (depois do parecer), junto de "Registrar reanálise e gravar no
ERP", três botões: "Liberar apenas limite temporariamente", "Liberar apenas prazo temporariamente" e "Liberar limite e
prazo temporariamente". Eles usam o limite, o prazo e a justificativa do próprio formulário (de 10 a 2.000 letras:
para qual venda, quem pediu).

O que é temporário e o que fica de vez: em "limite e prazo", o que estiver diferente do cadastro vai para o ERP e volta
dois dias úteis depois. Em "apenas limite", só o limite é temporário; o prazo do formulário, se for diferente do cadastro,
fica de vez. Em "apenas prazo", só o prazo é temporário; o limite do formulário, se for diferente do cadastro, fica de
vez. Exemplo: cadastro com R$ 5.000 e 28 DIAS, formulário com R$ 8.000 e 07 DIAS, botão "apenas prazo": o ERP fica com
R$ 8.000 e 07 DIAS agora; dois dias úteis depois, o prazo volta para 28 DIAS e o limite continua R$ 8.000. O que estiver
igual ao cadastro não é mexido. Tudo vai ao ERP numa gravação só.

O que é reanálise: a parte que fica de vez é registrada como reanálise, igual às outras (com o parecer e os números do
dia; conta no prazo mínimo entre reanálises, que impede o aumento de limite de vez dentro dele). A parte temporária
não é reanálise: não muda a decisão mais recente do cliente nem conta nesse prazo, e ele não a impede.

Quem pode: as mesmas pessoas que podem gravar no ERP (Reavaliação de Crédito › Configurar, "Quem pode gravar no ERP").
Quem só tem a página vê as liberações do cliente, sem poder criar.

Quando volta: dois dias úteis depois, na mesma hora. Liberada na terça às 10:30, volta na quinta às 10:30; na sexta
às 16:00, volta na terça às 16:00. Os dias úteis são os do calendário do painel (Metas › Configurar): sábado e domingo
não contam (o sábado conta se a região estiver configurada assim), nem os feriados, nem os dias sem expediente
lançados lá. Vale o calendário do estado do cliente: o da Bahia para cliente da BA e o do Espírito Santo para os
outros. A página mostra o dia e a hora da volta antes de confirmar. Quem pode gravar também pode mandar voltar antes,
no botão "Voltar ao normal agora".

O valor normal: é o que estava no cadastro do ERP na hora da liberação (e não o da última reanálise). É para ele que
o cadastro volta.

Como volta: na hora marcada, o painel pede ao coletor a gravação de volta, pelo mesmo caminho das outras gravações
(bi/gravacao.py): o coletor relê o cadastro e só grava se ele está como o painel espera. A volta só desfaz o que
ainda está com o valor temporário, campo a campo. Se alguém mudou o limite no ERP nesse meio tempo, o limite fica
como a pessoa deixou e só o prazo volta (e vice-versa). Se os dois já foram mudados, nada é desfeito e a liberação é
encerrada dizendo isso.

Quando a volta não dá: com o coletor parado, sem sinal ou com a gravação desligada, a liberação continua em vigor e a
página mostra que ela devia ter voltado e por quê; a volta é feita assim que o coletor puder. Se o cadastro do cliente
está em uso no ERP, ou o coletor não consegue gravar naquele momento, o painel tenta de novo a cada 5 minutos (até 40
vezes). Se o coletor recusa por um motivo que não se resolve sozinho (o prazo normal ficou inativo no ERP, o cliente
saiu do cadastro), a liberação fica marcada como "precisa de atenção": alguém acerta no ERP e a dá por resolvida, ou
manda tentar de novo.

Liberação e gravação definitiva: enquanto a liberação está em vigor, a página mostra a liberação no lugar da
comparação com a decisão mais recente. Se, nesse meio tempo, alguém grava no ERP uma decisão definitiva do cliente
(pelo botão de registrar e gravar), a liberação é encerrada quando o coletor confirma essa gravação, e nada volta
sozinho: vale a decisão nova. Se a gravação definitiva não for feita (o coletor recusou ou não atendeu), a liberação
continua e volta na hora marcada. Se a reanálise nova libera exatamente o valor temporário, ele vira definitivo.

Uma de cada vez: cada cliente tem no máximo uma liberação em aberto. Para liberar outro valor, primeiro se manda a
atual voltar ao normal.

O que a página mostra: na página do cliente, a liberação em vigor (o temporário, o normal, quem liberou e quando
volta) e as anteriores, com o desfecho de cada uma. Não há uma lista de todas as liberações em aberto: cada uma
aparece no cliente dela.

Cliente sem prazo: o cadastro que está sem prazo no ERP não pode ter liberação temporária, porque a gravação sempre
leva um prazo e não haveria como devolver o "sem prazo". Primeiro se define o prazo dele por uma reanálise.

Notas técnicas: tabela credito_liberacoes (migração 055), uma linha por liberação, nunca apagada. A ida e a volta são
linhas de credito_gravacoes com a origem "liberacao" e "volta". O acerto das situações roda a cada sinal do coletor
(GravacoesNoERP.do_sinal chama acertar) e a cada leitura da página do cliente; as voltas só são pedidas no sinal. O
coletor não mudou: são as mesmas ordens de limite e prazo.
"""
from __future__ import annotations

import datetime as dt
import logging

from .agenda import calendario
from .banco import hora
from .calendario import UM_DIA, Calendario
from .conversas import NaoEncontrada, id_valido
from .gravacao import AVISO_PC, MUDOU, SEM_PERMISSAO, TOLERANCIA, TRAVA, _mesmo
from .ordem_gravacao import nome_prazo
from .reanalise import MAX_JUSTIFICATIVA, MIN_JUSTIFICATIVA, _reais

log = logging.getLogger("bi.liberacao")

DIAS_UTEIS = 2                 # depois de quantos dias úteis o cadastro volta ao normal (era 1 até 23/12/2026)
ABERTAS = ("gravando", "em_vigor", "voltando", "problema")  # uma por cliente (o índice único do banco)
NOVA_TENTATIVA = 5 * 60        # segundos até pedir de novo uma volta que o coletor não conseguiu fazer
MAX_VOLTAS = 40                # pedidos de volta de uma liberação antes de ela ficar esperando alguém
ATRASO = 10 * 60               # segundos depois da hora marcada para a página dizer que a volta está atrasada
MAX_HISTORICO = 30
QUEM_VOLTA = "Painel (volta da liberação temporária)"
CAMPOS = ("id", "id_cliente", "cliente", "regiao", "limite_normal", "limite_temporario", "id_prazo_normal",
          "prazo_normal", "id_prazo_temporario", "prazo_temporario", "justificativa", "feita_em", "feita_por_nome",
          "volta_em", "tentar_em", "situacao", "encerrada_em", "desfecho", "voltou_limite", "voltou_prazo",
          "encerrada_por", "encerrada_por_nome")
_VALORES = ("limite_normal", "limite_temporario")


def regiao_do_estado(uf: str | None) -> str:
    """O calendário de dias úteis que vale para o cliente: o da Bahia para cliente da BA, o do ES para os outros."""
    return "BA" if str(uf or "").strip().upper() == "BA" else "ES"


def proximo_dia_util(cal: Calendario, dia: dt.date, regiao: str) -> dt.date:
    """O primeiro dia depois de `dia` que conta como dia útil na região (o de meio expediente conta)."""
    d = dia + UM_DIA
    for _ in range(60):
        if cal.dia(d, regiao)["peso"] > 0:
            break
        d += UM_DIA
    return d


def volta_em(feita_em: dt.datetime, cal: Calendario, regiao: str, dias: int = DIAS_UTEIS) -> dt.datetime:
    """Quando a liberação feita em `feita_em` volta ao normal: `dias` dias úteis depois, na mesma hora."""
    local = feita_em.astimezone()
    dia = local.date()
    for _ in range(dias):
        dia = proximo_dia_util(cal, dia, regiao)
    return local.replace(year=dia.year, month=dia.month, day=dia.day)


def _linha(r) -> dict:
    d = dict(zip(CAMPOS, r))
    for k in _VALORES:
        d[k] = None if d[k] is None else float(d[k])
    return d


def alvo_da_volta(lib: dict, erp: dict) -> dict:
    """O que a volta grava, partindo de como o cadastro está (erp: limite, id_prazo, prazo): cada campo liberado volta
    ao normal só se ainda está com o valor temporário. voltou_limite e voltou_prazo: True = volta; False = foi mudado no
    ERP e fica como está; None = o campo não tinha sido liberado."""
    alvo = {"limite": erp["limite"] or 0.0, "id_prazo": erp["id_prazo"], "prazo": erp["prazo"], "voltou_limite": None,
            "voltou_prazo": None}
    if lib["limite_temporario"] is not None:
        alvo["voltou_limite"] = abs(alvo["limite"] - lib["limite_temporario"]) < TOLERANCIA
        if alvo["voltou_limite"]:
            alvo["limite"] = lib["limite_normal"]
    if lib["id_prazo_temporario"] is not None:
        alvo["voltou_prazo"] = erp["id_prazo"] == lib["id_prazo_temporario"]
        if alvo["voltou_prazo"]:
            alvo["id_prazo"], alvo["prazo"] = lib["id_prazo_normal"], lib["prazo_normal"]
    return alvo


def _o_que_voltou(lib: dict, voltou_limite, voltou_prazo) -> str:
    """O desfecho de uma volta feita, em palavras."""
    partes = []
    if voltou_limite:
        partes.append("o limite voltou ao normal")
    elif voltou_limite is False:
        partes.append("o limite já tinha sido mudado no ERP e ficou como estava")
    if voltou_prazo:
        partes.append("o prazo voltou ao normal")
    elif voltou_prazo is False:
        partes.append("o prazo já tinha sido mudado no ERP e ficou como estava")
    return "; ".join(partes) or "voltou ao normal"


class LiberacoesTemporarias:
    """As liberações temporárias de limite e prazo. gravacoes: os pedidos de gravação no ERP (bi/gravacao.py), por onde
    vão a ida e a volta; configuracao: as regras das Metas, de onde sai o calendário dos dias úteis (None = só os
    feriados automáticos); ativo: o site."""

    def __init__(self, banco, credito, gravacoes, configuracao, ativo: bool):
        self.banco, self.credito, self.gravacoes, self.configuracao, self.ativo = banco, credito, gravacoes, configuracao, ativo

    def _agora(self) -> dt.datetime:
        return self.gravacoes._agora()

    def _regiao(self, cliente: int) -> str:
        try:
            linhas = self.credito.cache.consulta("SELECT uf FROM clientes_detalhes WHERE id = ? LIMIT 1", [cliente])
        except Exception:  # o cache ainda sem o detalhe dos clientes
            linhas = []
        return regiao_do_estado(linhas[0][0] if linhas else None)

    # --- a página ----------------------------------------------------------------------------------------------------
    def _item(self, d: dict, agora: dt.datetime) -> dict:
        atrasada = d["situacao"] == "em_vigor" and (agora - d["volta_em"]).total_seconds() > ATRASO
        return {"id": d["id"], "id_cliente": d["id_cliente"], "cliente": d["cliente"], "situacao": d["situacao"],
                "feita_em": hora(d["feita_em"]), "feita_por": d["feita_por_nome"] or "usuário excluído",
                "limite_normal": d["limite_normal"], "limite_temporario": d["limite_temporario"],
                "prazo_normal": d["prazo_normal"], "prazo_temporario": d["prazo_temporario"],
                "justificativa": d["justificativa"], "volta_em": hora(d["volta_em"]),
                "encerrada_em": hora(d["encerrada_em"]), "desfecho": d["desfecho"],
                "voltou_limite": d["voltou_limite"], "voltou_prazo": d["voltou_prazo"],
                "encerrada_por": d["encerrada_por_nome"], "atrasada": atrasada,
                # por que a volta atrasada ainda não foi feita (o coletor parado, ou o último erro dele)
                "motivo_do_atraso": (self.gravacoes._indisponivel() or d["desfecho"]) if atrasada else None}

    def do_cliente(self, cliente: int, usuario: dict) -> dict:
        """Para a página do cliente: se a pessoa pode liberar, quando voltaria uma liberação feita agora, a liberação
        em aberto (ou None) e as anteriores, da mais nova para a mais antiga."""
        agora = self._agora()
        prevista = volta_em(agora, calendario(self.configuracao), self._regiao(cliente))
        with self.banco.conexao() as con:
            linhas = [_linha(r) for r in con.execute(
                f"SELECT {', '.join(CAMPOS)} FROM credito_liberacoes WHERE id_cliente = %s ORDER BY id DESC LIMIT %s",
                [cliente, MAX_HISTORICO]).fetchall()]
        itens = [self._item(d, agora) for d in linhas]
        ativa = next((x for x in itens if x["situacao"] in ABERTAS), None)
        return {"pode": self.gravacoes.pode(usuario), "volta_prevista": hora(prevista), "ativa": ativa,
                "historico": [x for x in itens if x is not ativa]}

    # --- liberar -----------------------------------------------------------------------------------------------------
    def liberar(self, usuario: dict, dados: dict) -> dict:
        """Registra a liberação e pede a gravação no ERP: {chave, cliente, limite (R$), prazo (o nome), justificativa,
        limite_visto, prazo_visto (o cadastro que a página mostrava), temporario ("limite", "prazo" ou "os_dois", que é
        o padrão)}. O limite e o prazo são os do formulário; o que for igual ao cadastro (ou vier vazio) não é mexido.
        Com "os_dois", o que estiver diferente é temporário. Com "limite" ou "prazo", só esse campo é temporário, e o
        outro, se estiver diferente, fica de vez: é registrado como reanálise (Reanalises.registrar, com pedido,
        dados_ate e passar_bloqueio, também de `dados`) e vai ao ERP na mesma gravação. Sem a permissão ->
        PermissionError; o resto -> ValueError. Devolve o id, a reanálise registrada junto (ou None) e a lista nova do
        cliente."""
        if not self.ativo:
            raise ValueError(AVISO_PC)
        if not self.gravacoes.pode(usuario):
            raise PermissionError(SEM_PERMISSAO)
        chave = id_valido(dados.get("chave"))
        if not chave:
            raise ValueError("o formulário expirou; recarregue a página")
        try:
            cliente = int(dados.get("cliente"))
        except (TypeError, ValueError):
            raise ValueError("escolha um cliente") from None
        justificativa = str(dados.get("justificativa") or "").strip()
        if len(justificativa) < MIN_JUSTIFICATIVA:
            raise ValueError(f"escreva a justificativa (pelo menos {MIN_JUSTIFICATIVA} letras): para qual venda é a liberação")
        if len(justificativa) > MAX_JUSTIFICATIVA:
            raise ValueError(f"a justificativa passou de {MAX_JUSTIFICATIVA} letras")
        reanalises = self.gravacoes.reanalises
        lista = reanalises.listar(cliente, usuario)
        with self.banco.conexao() as con:  # o mesmo envio de novo (clique duplo, a rede repetiu) não grava outra vez
            antiga = con.execute("SELECT id, id_cliente, feita_por FROM credito_liberacoes WHERE chave = %s",
                                 [chave]).fetchone()
        if antiga is not None:
            if (antiga[1], antiga[2]) != (cliente, usuario["id"]):
                raise ValueError("o formulário expirou; recarregue a página")
            return {"id": antiga[0], "ja_existia": True, **lista}
        g = lista["gravacao"]
        erp = g["erp"]
        if g["indisponivel"]:
            raise ValueError(f"Não deu para liberar agora: {g['indisponivel']}.")
        if (g["ultimo"] or {}).get("situacao") == "aguardando":
            raise ValueError("já há uma gravação em andamento para este cliente; espere ela terminar")
        if lista["liberacoes"]["ativa"]:
            raise ValueError("este cliente já está com uma liberação temporária em aberto: mande-a voltar ao normal antes "
                             "de liberar outra")
        try:
            visto = float(dados.get("limite_visto"))
        except (TypeError, ValueError):
            raise ValueError(MUDOU) from None
        if not _mesmo(visto, dados.get("prazo_visto"), erp["limite"], erp["prazo"]):
            raise ValueError(MUDOU)
        if not erp["id_prazo"]:
            raise ValueError("este cliente está sem prazo no cadastro do ERP: defina o prazo dele por uma reanálise antes de "
                             "fazer uma liberação temporária")
        temporario = dados.get("temporario") or "os_dois"
        if temporario not in ("limite", "prazo", "os_dois"):
            raise ValueError("escolha o que fica temporário: só o limite, só o prazo ou os dois")
        # o limite e o prazo do formulário: o que for igual ao cadastro (ou vier vazio) não muda nada
        novo = {"limite": erp["limite"], "id_prazo": erp["id_prazo"], "prazo": erp["prazo"]}  # o que vai para o ERP agora
        limite_form = numero_form = prazo_form = None
        if dados.get("limite") not in (None, ""):
            valor = _reais(dados.get("limite"), "digite o limite em reais", zero=True)
            if abs(valor - erp["limite"]) >= TOLERANCIA:
                limite_form = novo["limite"] = valor
        if dados.get("prazo") not in (None, ""):
            prazo = dados.get("prazo")
            if not isinstance(prazo, str) or prazo not in lista["prazos"]:
                raise ValueError("escolha o prazo na lista (os prazos do ERP)")
            if nome_prazo(prazo) != nome_prazo(erp["prazo"]):
                numero, falta = self.credito.prazo_pelo_nome(prazo)
                if numero is None:
                    raise ValueError(f"Não deu para liberar esse prazo: {falta}.")
                if numero != erp["id_prazo"]:
                    numero_form, prazo_form = numero, prazo
                    novo["id_prazo"], novo["prazo"] = numero, prazo
        if temporario == "limite" and limite_form is None:
            raise ValueError("o limite é o mesmo que já está no cadastro do ERP: não há limite para liberar temporariamente")
        if temporario == "prazo" and numero_form is None:
            raise ValueError("o prazo é o mesmo que já está no cadastro do ERP: não há prazo para liberar temporariamente")
        if limite_form is None and numero_form is None:
            raise ValueError("o limite e o prazo são os mesmos que já estão no cadastro do ERP: mude o que vai ser liberado "
                             "temporariamente")
        # o que é temporário (volta ao cadastro de agora) e o que fica de vez
        limite_normal = limite_temp = id_prazo_normal = prazo_normal = id_prazo_temp = prazo_temp = None
        if limite_form is not None and temporario != "prazo":
            limite_normal, limite_temp = round(erp["limite"], 2), limite_form
        if numero_form is not None and temporario != "limite":
            id_prazo_normal, prazo_normal = erp["id_prazo"], nome_prazo(erp["prazo"])
            id_prazo_temp, prazo_temp = numero_form, nome_prazo(prazo_form)
        limite_de_vez = limite_form if limite_temp is None else None
        prazo_de_vez = prazo_form if id_prazo_temp is None else None
        regiao = self._regiao(cliente)
        agora = self._agora()
        volta = volta_em(agora, calendario(self.configuracao), regiao)  # antes da transação: lê as regras
        nome = lista["cadastro"]["nome"]
        id_reanalise = None
        if limite_de_vez is not None or prazo_de_vez is not None:
            # A parte que fica de vez é uma reanálise como as outras (o parecer, o prazo mínimo entre reanálises): é
            # registrada antes de a gravação ser pedida, com o limite e o prazo que valem depois da volta. O mesmo
            # envio de novo não registra outra (a chave é a mesma).
            if prazo_de_vez is None and erp["prazo"] not in lista["prazos"]:
                raise ValueError("o prazo de hoje do cliente não está mais na lista de prazos do ERP: registre a reanálise "
                                 "com um prazo da lista antes de liberar o prazo temporariamente")
            id_reanalise = reanalises.registrar(usuario, {
                "chave": chave, "cliente": cliente, "pedido": dados.get("pedido"),
                "liberado": limite_de_vez if limite_de_vez is not None else erp["limite"],
                "prazo": prazo_de_vez if prazo_de_vez is not None else erp["prazo"],
                "justificativa": justificativa, "dados_ate": dados.get("dados_ate"),
                "passar_bloqueio": dados.get("passar_bloqueio")})["id"]
        try:
            with self.banco.conexao() as con:
                con.execute("SELECT pg_advisory_xact_lock(%s::int, %s::int)", [TRAVA, cliente])
                if con.execute("SELECT 1 FROM credito_liberacoes WHERE id_cliente = %s AND situacao = ANY(%s)",
                               [cliente, list(ABERTAS)]).fetchone():
                    raise ValueError("este cliente já está com uma liberação temporária em aberto")
                id_ = con.execute(
                    "INSERT INTO credito_liberacoes (chave, id_cliente, cliente, regiao, limite_normal, limite_temporario, "
                    "id_prazo_normal, prazo_normal, id_prazo_temporario, prazo_temporario, justificativa, feita_em, "
                    "feita_por, feita_por_nome, volta_em) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                    "(SELECT id FROM usuarios WHERE id = %s), %s, %s) RETURNING id",
                    [chave, cliente, nome, regiao, limite_normal, limite_temp, id_prazo_normal, prazo_normal, id_prazo_temp,
                     prazo_temp, justificativa, agora, usuario["id"], usuario["nome"], volta]).fetchone()[0]
                # uma gravação só leva o temporário e o que fica de vez
                self.gravacoes.inserir(con, cliente, nome, "liberacao", id_, erp, novo, usuario["id"], usuario["nome"])
        except ValueError as e:
            if id_reanalise is None:
                raise
            raise ValueError(f"a reanálise foi registrada, mas a liberação temporária não: {e}. Para pôr a reanálise no "
                             "ERP, use “Gravar no ERP”, em “Reanálises deste cliente”") from None
        log.info("%s fez a liberação temporária %s: cliente %s, limite %s -> %s, prazo %s -> %s, volta em %s%s",
                 usuario["login"], id_, cliente, limite_normal, limite_temp, prazo_normal, prazo_temp, hora(volta),
                 "" if id_reanalise is None else f"; de vez, pela reanálise {id_reanalise}: "
                 f"{'limite ' + format(limite_de_vez, '.2f') if limite_de_vez is not None else 'prazo ' + str(prazo_de_vez)}")
        return {"id": id_, "ja_existia": False, "reanalise": id_reanalise, **reanalises.listar(cliente, usuario)}

    # --- voltar antes da hora, e o que precisa de alguém -----------------------------------------------------------------
    def _uma(self, con, id_, permitidos) -> dict:
        """A liberação, travada para mudar. A de um cliente fora dos vendedores do acesso de quem pede não existe para
        a pessoa (permitidos None = todos)."""
        try:
            id_ = int(id_)
        except (TypeError, ValueError):
            raise NaoEncontrada("liberação não encontrada") from None
        linha = con.execute(f"SELECT {', '.join(CAMPOS)} FROM credito_liberacoes WHERE id = %s FOR UPDATE", [id_]).fetchone()
        if linha is None or not self.credito.no_acesso(linha[CAMPOS.index("id_cliente")], permitidos):
            raise NaoEncontrada("liberação não encontrada")
        return _linha(linha)

    def voltar_agora(self, usuario: dict, id_, permitidos=None) -> dict:
        """"Voltar ao normal agora": adianta a volta de uma liberação em vigor. A volta é pedida na hora, se o coletor
        puder; senão, assim que ele puder. permitidos: os vendedores do acesso de quem pede (None = todos). Devolve a
        lista nova do cliente."""
        if not self.gravacoes.pode(usuario):
            raise PermissionError(SEM_PERMISSAO)
        agora = self._agora()
        pode_pedir = self.gravacoes._indisponivel() is None
        with self.banco.conexao() as con:
            lib = self._uma(con, id_, permitidos)
            if lib["situacao"] != "em_vigor":
                raise ValueError("esta liberação não está em vigor (ela pode já ter voltado ao normal)")
            con.execute("UPDATE credito_liberacoes SET volta_em = LEAST(volta_em, %s), tentar_em = NULL, encerrada_por = "
                        "(SELECT id FROM usuarios WHERE id = %s), encerrada_por_nome = %s WHERE id = %s",
                        [agora, usuario["id"], usuario["nome"], lib["id"]])
            self.acertar(con, agora, pedir_voltas=pode_pedir)
        log.info("%s mandou a liberação temporária %s voltar ao normal agora", usuario["login"], lib["id"])
        return self.gravacoes.reanalises.listar(lib["id_cliente"], usuario)

    def resolver(self, usuario: dict, id_, como, permitidos=None) -> dict:
        """Para a liberação que precisa de atenção (a volta não deu): como = "tentar" manda o painel tentar a volta de
        novo; "encerrar" dá por resolvida (alguém acertou o cadastro no ERP). permitidos: os vendedores do acesso de
        quem pede (None = todos). Devolve a lista nova do cliente."""
        if not self.gravacoes.pode(usuario):
            raise PermissionError(SEM_PERMISSAO)
        if como not in ("tentar", "encerrar"):
            raise ValueError("escolha tentar de novo ou dar por resolvida")
        agora = self._agora()
        with self.banco.conexao() as con:
            lib = self._uma(con, id_, permitidos)
            if lib["situacao"] != "problema":
                raise ValueError("esta liberação não está esperando ninguém")
            if como == "tentar":
                con.execute("UPDATE credito_liberacoes SET situacao = 'em_vigor', tentar_em = NULL, desfecho = NULL "
                            "WHERE id = %s", [lib["id"]])
                self.acertar(con, agora, pedir_voltas=self.gravacoes._indisponivel() is None)
            else:
                # o painel não desfez nada: voltou_limite e voltou_prazo ficam vazios
                con.execute("UPDATE credito_liberacoes SET situacao = 'encerrada', encerrada_em = %s, desfecho = %s, "
                            "voltou_limite = NULL, voltou_prazo = NULL, encerrada_por = (SELECT id FROM usuarios WHERE "
                            "id = %s), encerrada_por_nome = %s WHERE id = %s",
                            [agora, f"dada por resolvida por {usuario['nome']}, que conferiu o cadastro no ERP; antes disso, "
                                    f"{lib['desfecho'] or 'o painel não tinha conseguido voltar o cadastro'}"[:600],
                             usuario["id"], usuario["nome"], lib["id"]])
        log.info("%s %s a liberação temporária %s", usuario["login"],
                 "mandou tentar de novo a volta da" if como == "tentar" else "deu por resolvida", lib["id"])
        return self.gravacoes.reanalises.listar(lib["id_cliente"], usuario)

    def encerrar_por_definitiva(self, con, cliente: int, agora: dt.datetime, virou: bool = False) -> None:
        """Uma decisão definitiva do cliente foi gravada (ou já estava) no ERP: a liberação em vigor dele, ou a que
        esperava alguém, acaba aqui, e nada volta sozinho. virou: a decisão nova é o próprio valor temporário, que passa
        a ser o definitivo."""
        texto = ("o valor temporário virou definitivo por uma reanálise: não voltou ao valor de antes" if virou
                 else "substituída por uma gravação definitiva no ERP: não voltou ao valor de antes")
        con.execute("UPDATE credito_liberacoes SET situacao = 'encerrada', encerrada_em = %s, desfecho = %s, "
                    "voltou_limite = NULL, voltou_prazo = NULL WHERE id_cliente = %s AND situacao IN ('em_vigor', 'problema')",
                    [agora, texto, cliente])

    @staticmethod
    def _definitiva_depois(con, lib: dict) -> bool:
        """O painel gravou no ERP (ou achou já gravada) uma decisão do cliente, reanálise ou capa, pedida depois desta
        liberação?"""
        return con.execute(
            "SELECT 1 FROM credito_gravacoes WHERE id_cliente = %s AND origem IN ('reanalise', 'capa') AND situacao IN "
            "('gravado', 'ja_estava') AND pedido_em >= %s LIMIT 1", [lib["id_cliente"], lib["feita_em"]]).fetchone() is not None

    # --- o acerto das situações e as voltas ----------------------------------------------------------------------------
    @staticmethod
    def _pedido(con, origem: str, id_: int) -> dict | None:
        r = con.execute("SELECT situacao, codigo, erro, resolvido_em FROM credito_gravacoes WHERE origem = %s AND "
                        "id_origem = %s ORDER BY id DESC LIMIT 1", [origem, id_]).fetchone()
        return dict(zip(("situacao", "codigo", "erro", "resolvido_em"), r)) if r else None

    def acertar(self, con, agora: dt.datetime, pedir_voltas: bool) -> None:
        """Acerta cada liberação em aberto com o que o coletor respondeu aos pedidos dela e, com pedir_voltas (o coletor
        está no ar e gravando), pede a volta das que venceram. Na transação de quem chama."""
        linhas = [_linha(r) for r in con.execute(
            f"SELECT {', '.join(CAMPOS)} FROM credito_liberacoes WHERE situacao = ANY(%s) ORDER BY id FOR UPDATE",
            [list(ABERTAS)]).fetchall()]
        for lib in linhas:
            situacao, tentar = lib["situacao"], lib["tentar_em"]
            if situacao in ("em_vigor", "problema") and self._definitiva_depois(con, lib):
                # uma decisão definitiva foi gravada por cima: vale ela, e nada volta sozinho
                self.encerrar_por_definitiva(con, lib["id_cliente"], agora)
                log.info("liberação temporária %s (cliente %s): encerrada por uma gravação definitiva", lib["id"],
                         lib["id_cliente"])
                continue
            if situacao == "gravando":
                p = self._pedido(con, "liberacao", lib["id"])
                if p and p["situacao"] in ("gravado", "ja_estava"):
                    situacao = self._mudar(con, lib, "em_vigor")
                elif not p or p["situacao"] != "aguardando":
                    situacao = self._mudar(con, lib, "nao_gravada", encerrada_em=agora, desfecho=(
                        f"não foi gravada no ERP: {(p or {}).get('erro') or 'o pedido de gravação não foi criado'}"))
            elif situacao == "voltando":
                p = self._pedido(con, "volta", lib["id"])
                if p and p["situacao"] in ("gravado", "ja_estava"):
                    situacao = self._mudar(con, lib, "encerrada", encerrada_em=agora, desfecho=(
                        "o cadastro já estava com os valores normais" if p["situacao"] == "ja_estava"
                        else _o_que_voltou(lib, lib["voltou_limite"], lib["voltou_prazo"])))
                elif p and p["situacao"] == "aguardando":
                    pass
                elif p and p["situacao"] == "recusado" and p["codigo"] == "mudou":
                    # o cadastro não estava como o painel esperava: recomeça, agora com o que o coletor achou lá
                    tentar = None
                    situacao = self._mudar(con, lib, "em_vigor", tentar_em=None, voltou_limite=None, voltou_prazo=None)
                elif not p or p["situacao"] in ("expirado", "falhou") or p["codigo"] == "desligada":
                    # o coletor não conseguiu (cadastro em uso, banco do ERP fora do ar, erro ao gravar, gravação
                    # desligada): tenta mais tarde, até MAX_VOLTAS pedidos
                    tentar = agora + dt.timedelta(seconds=NOVA_TENTATIVA)
                    situacao = self._mudar(con, lib, "em_vigor", tentar_em=tentar, desfecho=(p or {}).get("erro"),
                                           voltou_limite=None, voltou_prazo=None)
                else:  # recusado por um motivo que não se resolve sozinho (o prazo normal inativo, o cliente fora do ERP)
                    situacao = self._mudar(con, lib, "problema", desfecho=f"o coletor não conseguiu voltar ao normal: "
                                                                          f"{p['erro'] or 'sem motivo informado'}")
            if situacao == "em_vigor" and pedir_voltas and lib["volta_em"] <= agora and (tentar is None or tentar <= agora):
                self._pedir_volta(con, lib, agora)

    @staticmethod
    def _mudar(con, lib: dict, situacao: str, **campos) -> str:
        nomes = ["situacao", *campos]
        valores = [situacao, *((v[:600] if isinstance(v, str) else v) for v in campos.values())]
        con.execute(f"UPDATE credito_liberacoes SET {', '.join(n + ' = %s' for n in nomes)} WHERE id = %s",
                    [*valores, lib["id"]])
        if situacao in ("encerrada", "nao_gravada", "problema"):
            log.info("liberação temporária %s (cliente %s): %s%s", lib["id"], lib["id_cliente"], situacao,
                     f" - {campos['desfecho']}" if campos.get("desfecho") else "")
        return situacao

    def _pedir_volta(self, con, lib: dict, agora: dt.datetime) -> None:
        """Pede ao coletor a gravação de volta de uma liberação em vigor que venceu, partindo de como o cadastro está
        (a última leitura do ERP ou a última resposta do coletor)."""
        cliente = lib["id_cliente"]
        # um pedido por cliente de cada vez, também contra quem clica em gravar neste instante (a mesma trava de lá)
        con.execute("SELECT pg_advisory_xact_lock(%s::int, %s::int)", [TRAVA, cliente])
        if con.execute("SELECT 1 FROM credito_gravacoes WHERE id_cliente = %s AND situacao = 'aguardando'",
                       [cliente]).fetchone():
            return  # outro pedido deste cliente em andamento: fica para o sinal seguinte
        if con.execute("SELECT count(*) FROM credito_gravacoes WHERE origem = 'volta' AND id_origem = %s",
                       [lib["id"]]).fetchone()[0] >= MAX_VOLTAS:
            self._mudar(con, lib, "problema", desfecho=f"o painel pediu a volta {MAX_VOLTAS} vezes e o coletor não "
                                                       "conseguiu gravar: confira o cadastro no ERP")
            return
        try:
            cadastro = self.credito.cadastro(cliente)
        except ValueError:
            self._mudar(con, lib, "problema", desfecho="o cliente não está mais no cadastro que o painel lê do ERP")
            return
        except RuntimeError:
            return  # os dados do ERP ainda estão chegando: no sinal seguinte
        erp = self.gravacoes._erp(cliente, cadastro, self.gravacoes._ultima_resposta(con, cliente))
        if erp["id_prazo"] is None:
            return  # a leitura ainda não traz os números dos prazos
        alvo = alvo_da_volta(lib, erp)
        if not alvo["voltou_limite"] and not alvo["voltou_prazo"]:
            self._mudar(con, lib, "encerrada", encerrada_em=agora, voltou_limite=alvo["voltou_limite"],
                        voltou_prazo=alvo["voltou_prazo"],
                        desfecho="o cadastro do ERP já não estava com o valor temporário (alguém mudou lá): nada foi desfeito")
            return
        if not alvo["id_prazo"]:
            self._mudar(con, lib, "problema", desfecho="o cliente ficou sem prazo no cadastro do ERP: o painel não tem "
                                                       "como gravar a volta")
            return
        quem = lib["encerrada_por_nome"] or QUEM_VOLTA
        self.gravacoes.inserir(con, cliente, lib["cliente"], "volta", lib["id"], erp, alvo, lib["encerrada_por"], quem)
        self._mudar(con, lib, "voltando", voltou_limite=alvo["voltou_limite"], voltou_prazo=alvo["voltou_prazo"],
                    tentar_em=None)
        log.info("liberação temporária %s (cliente %s): volta pedida ao coletor (limite %.2f -> %.2f, prazo %s -> %s)",
                 lib["id"], cliente, erp["limite"] or 0, alvo["limite"], erp["prazo"], alvo["prazo"])
