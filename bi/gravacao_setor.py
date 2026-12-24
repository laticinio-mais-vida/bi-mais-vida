"""Troca de setor (página Custo Pessoal): o setor e a aba da planilha de uma pessoa, e o setor no cadastro do ERP.

Para que serve: o RH troca na página o setor de alguém (ou a aba da planilha em que a pessoa aparece). Para quem é da
Laticínio, o setor vai também para o cadastro do funcionário no ERP (Magis), pelo coletor, do mesmo jeito que o limite
e o prazo da página de crédito (bi/gravacao.py): é a segunda e última coisa que o painel muda no ERP.

O que vai para o ERP e o que fica no BI:
- A aba da planilha (grupo) fica sempre só no BI: o ERP não tem.
- O setor de quem está num extrato da Laticínio (CNPJ 96.845.748, matriz e filiais) e tem exatamente um cadastro ativo
  com o CPF dele no ERP vai para o ERP (FUNCIONARIOS.ID_SETOR). Só pode ser um dos setores que existem no ERP
  (SETORES), menos os marcados "NAO USAR". O BI muda quando o coletor confirma: até lá a página mostra "gravando".
- O setor de quem é de outra empresa (Transportadora, Fazenda: o painel só lê o banco da Laticínio) fica só no BI.
  Também fica só no BI, e a página diz por quê, o de quem é da Laticínio e não tem um cadastro ativo único no ERP.

Quem pode: trocar no BI, quem tem a página Custo Pessoal. Gravar no ERP, só as pessoas que o administrador marcar na
própria página ("Quem pode gravar o setor no Magis", regras "custo_pessoal"), entre as que têm a página. Ninguém vem
marcado, nem o administrador. Quem não pode vê a troca da Laticínio sem poder pedir.

As proteções (as mesmas do crédito):
- A página mostra o antes e o depois e pede confirmação; o pedido leva o que a pessoa viu (antes). Se o cadastro do BI
  mudou enquanto ela conferia, nada é gravado e a página pede para ver de novo.
- Só entram pessoas que estão em algum extrato da folha enviado.
- Uma troca em andamento no ERP por pessoa; os pedidos da mesma pessoa passam um de cada vez (trava no banco).
- O site não manda comando ao ERP: manda uma ordem assinada só com campos (bi/ordem_gravacao.py), e o coletor tem uma
  instrução fixa para ela (bi/fb_gravacao.py). Ele relê o cadastro, recusa se o setor já não é o que a pessoa viu, se
  o CPF não confere, se o cadastro está inativo ou se o setor novo não existe mais; grava uma coluna de uma linha,
  relê e só então confirma.
- O coletor precisa estar dando sinal, com a gravação ligada ([gravacao] ligada = sim no config.ini dele, a mesma
  chave do crédito) e com o código que conhece a ordem de setor. O pedido que ele não atende em 3 minutos expira sem
  gravar nada.
- Toda troca fica em rh_trocas_setor (migração 058): quem pediu, quando, o antes, o novo e o que o coletor respondeu.

Notas técnicas: o número das trocas vem da sequência de credito_gravacoes, porque o resultado do coletor volta só com
o número e a hora: assim um resultado nunca cai num pedido do outro tipo. Os funcionários e os setores do ERP vêm do
cache (funcionarios_erp e setores_erp, bi/cache.py). A permissão fica em ConfigCustoPessoal, chave gravar_erp.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading

from .acesso import eh_admin, paginas_permitidas
from .banco import hora
from .configuracao import RegrasNoBanco
from .fb_gravacao import setor_que_nao_se_usa
from .gravacao import EXPIRA, SEM_SINAL
from .ordem_gravacao import MAX_POR_VEZ, TIPO_SETOR, OrdemInvalida, montar_setor, nome_prazo
from .reanalise import _quem_grava

log = logging.getLogger("bi.gravacao_setor")

LATICINIO = "96845748"  # a raiz do CNPJ da Laticínio: a matriz e as filiais (o banco do ERP que o painel lê)
TRAVA = 58              # pg_advisory_xact_lock(TRAVA, hashtext(cpf)): os pedidos da mesma pessoa, um de cada vez
MAX_ITENS = 200
AVISO_PC = "A troca de setor é feita no site (bi.maisvida.cloud): neste computador a página só mostra."
SEM_PERMISSAO = ("seu acesso não inclui gravar o setor no Magis (o administrador escolhe quem pode, na própria página "
                 "Custo Pessoal)")
MUDOU = "o cadastro mudou enquanto você conferia: veja de novo como está e troque outra vez"
SEM_DADOS_DO_ERP = "os dados ainda não trazem os funcionários e os setores do ERP (chegam na próxima leitura do coletor)"
NAO_ATENDIDO = "o coletor não atendeu o pedido em 3 minutos; nada foi gravado"
SO_NO_BI = {
    "outra_empresa": "fica só no BI: o painel só lê o banco da Laticínio, e esta pessoa é de outra empresa",
    "sem_cadastro": "fica só no BI: não há cadastro ativo com este CPF no Magis",
    "varios": "fica só no BI: há mais de um cadastro ativo com este CPF no Magis",
}
CAMPOS = ("id", "cpf", "nome", "campo", "antes", "novo", "destino", "id_funcionario", "id_setor_antes", "id_setor_novo",
          "situacao", "pedido_em", "pedido_por_nome", "tentativas", "resolvido_em", "gravado_em", "setor_lido",
          "setor_lido_nome", "codigo", "erro")


def _valida(cfg: dict) -> dict:
    if not isinstance(cfg, dict):
        raise ValueError("configuração inválida")
    return {"versao": 1, "gravar_erp": _quem_grava(cfg.get("gravar_erp"))}


class ConfigCustoPessoal(RegrasNoBanco):
    """Quem pode gravar o setor no ERP (tabela regras, nome "custo_pessoal"), salvo pelo administrador."""

    nome = "custo_pessoal"
    _valida = staticmethod(_valida)

    def _padrao(self) -> dict:
        return {"versao": 1, "gravar_erp": []}


def _texto(valor) -> str:
    return " ".join(str(valor or "").split())


def _linha(r) -> dict:
    d = dict(zip(CAMPOS, r))
    for k in ("pedido_em", "resolvido_em"):
        d[k] = hora(d[k]) if d[k] else None
    d["gravado_em"] = d["gravado_em"].isoformat(timespec="seconds") if d["gravado_em"] else None
    return d


class TrocasDeSetor:
    """As trocas de setor e de aba. cache: o do ERP (funcionarios_erp, setores_erp); config: ConfigCustoPessoal; chave:
    a do envio dos dados ([publicacao] chave), que assina as ordens; ativo: o site (no PC a página só mostra); agora: o
    relógio (os testes trocam)."""

    def __init__(self, banco, cache, config, chave: str, ativo: bool, agora=None):
        self.banco, self.cache, self.config, self.chave, self.ativo = banco, cache, config, chave, ativo
        self._agora = agora or (lambda: dt.datetime.now().astimezone())
        self._trava = threading.Lock()
        self._coletor: dict | None = None  # o último sinal: {"em", "ligada", "tipos"}

    # --- quem pode ---------------------------------------------------------------------------------------------------
    def pode(self, usuario: dict) -> bool:
        """A pessoa tem a página Custo Pessoal e o administrador a marcou para gravar no ERP."""
        if not self.ativo or "custo_pessoal" not in paginas_permitidas(usuario):
            return False
        return usuario["id"] in self.config.atual().get("gravar_erp", [])

    # --- o coletor ---------------------------------------------------------------------------------------------------
    def _sem_coletor(self) -> str | None:
        with self._trava:
            c = self._coletor
        if c is None:
            return "o coletor ainda não deu sinal ao site (depois de o site reiniciar, ele volta em até 20 segundos)"
        if (self._agora() - c["em"]).total_seconds() > SEM_SINAL:
            return f"o coletor não dá sinal desde {c['em'].astimezone():%d/%m às %H:%M}"
        if c["ligada"] is None or TIPO_SETOR not in c["tipos"]:
            return "o coletor ainda não está preparado para gravar o setor no ERP (falta atualizar o programa dele)"
        if not c["ligada"]:
            return "a gravação no ERP está desligada no coletor"
        return None

    def _indisponivel(self) -> str | None:
        """Por que nenhuma troca pode ir ao ERP agora (None = pode)."""
        if not self.cache.pronto() or getattr(self.cache, "sem_funcionarios", True):
            return SEM_DADOS_DO_ERP
        return self._sem_coletor()

    def do_sinal(self, con, g: dict | None, ja: int = 0) -> list[dict]:
        """A cada sinal do coletor (bi/sincronizacao.py, na transação dele, depois das ordens do crédito): guarda o
        estado, aplica os resultados, expira o que ninguém atendeu e devolve as ordens assinadas das trocas que estão
        esperando. ja: quantas ordens do crédito já vão nesta resposta (as duas juntas não passam de MAX_POR_VEZ)."""
        agora = self._agora()
        with self._trava:
            self._coletor = {"em": agora, "ligada": None if g is None else g["ligada"],
                             "tipos": [] if g is None else g.get("tipos", [])}
        for r in reversed(g["resultados"]) if g else ():  # do mais antigo para o mais novo
            self._resultado(con, r, agora)
        self._expirar(con, agora)
        if not g or TIPO_SETOR not in g.get("tipos", []) or ja >= MAX_POR_VEZ:
            return []  # o coletor com o código anterior recusaria a ordem: o pedido espera (e expira)
        ordens = []
        for id_, funcionario, cpf, antes, setor, nome, pedido_em in con.execute(
                "SELECT id, id_funcionario, cpf, id_setor_antes, id_setor_novo, novo, pedido_em FROM rh_trocas_setor "
                "WHERE situacao = 'aguardando' ORDER BY id LIMIT %s", [MAX_POR_VEZ - ja]).fetchall():
            try:
                ordens.append(montar_setor(self.chave, id_, funcionario, cpf, antes, setor, nome,
                                           pedida_em=pedido_em.timestamp()))
            except OrdemInvalida as e:  # não devia acontecer: o pedido é conferido ao nascer
                con.execute("UPDATE rh_trocas_setor SET situacao = 'falhou', resolvido_em = %s, erro = %s WHERE id = %s",
                            [agora, f"o site não conseguiu montar a ordem: {e}"[:500], id_])
        return ordens

    @staticmethod
    def _resultado(con, r: dict, agora: dt.datetime) -> None:
        """Um resultado contado pelo coletor: só vale para a troca com o mesmo número e a mesma hora (os do crédito não
        acham nada aqui). Feito (gravado ou ja_estava): o cadastro do BI passa a ter o setor novo."""
        do_pedido = "id = %s AND floor(extract(epoch FROM pedido_em))::bigint = %s AND destino = 'erp'"
        if r["resultado"] == "ocupado":
            con.execute(f"UPDATE rh_trocas_setor SET tentativas = tentativas + 1, tentativa_em = %s, erro = %s "
                        f"WHERE {do_pedido} AND situacao = 'aguardando' AND tentativa_em IS DISTINCT FROM %s",
                        [r["em"], r["motivo"], r["id"], r["pedida_em"], r["em"]])
            return
        feito = r["resultado"] in ("gravado", "ja_estava")
        mudou = con.execute(
            f"UPDATE rh_trocas_setor SET situacao = %s, resolvido_em = %s, gravado_em = %s, setor_lido = %s, "
            f"setor_lido_nome = %s, codigo = %s, erro = %s WHERE {do_pedido} AND situacao IN ('aguardando', 'expirado') "
            f"RETURNING cpf, nome, novo, pedido_por_nome",
            [r["resultado"], agora, r["em"], r.get("setor_lido"), r.get("setor_lido_nome"),
             None if feito else r["codigo"], None if feito else (r["motivo"] or "o coletor não disse o motivo"),
             r["id"], r["pedida_em"]]).fetchone()
        if not mudou:
            return
        cpf, nome, novo, por = mudou
        if feito:
            con.execute("INSERT INTO rh_cadastro (cpf, nome, setor, atualizado_por_nome) VALUES (%s, %s, %s, %s) "
                        "ON CONFLICT (cpf) DO UPDATE SET setor = excluded.setor, atualizado_em = now(), "
                        "atualizado_por_nome = excluded.atualizado_por_nome", [cpf, nome, novo, por])
        log.info("troca de setor %s (%s) no ERP: %s%s", r["id"], nome, r["resultado"],
                 "" if feito else f" - {r['motivo']}")

    @staticmethod
    def _expirar(con, agora: dt.datetime) -> None:
        con.execute("UPDATE rh_trocas_setor SET situacao = 'expirado', resolvido_em = %s, erro = CASE WHEN tentativas > 0 "
                    "THEN left(COALESCE(erro, %s) || %s, 500) ELSE %s END WHERE situacao = 'aguardando' AND pedido_em < %s",
                    [agora, "o coletor não conseguiu gravar", " (em todas as tentativas, por 3 minutos); nada foi gravado",
                     NAO_ATENDIDO, agora - dt.timedelta(seconds=EXPIRA)])

    # --- o ERP -------------------------------------------------------------------------------------------------------
    def _setores_erp(self) -> dict[int, str]:
        """Os setores que podem ser escolhidos: os do ERP, menos os "NAO USAR" e os sem nome."""
        if not self.cache.pronto() or getattr(self.cache, "sem_funcionarios", True):
            return {}
        return {i: n for i, n in ((i, nome_prazo(n)) for i, n in self.cache.consulta("SELECT id, nome FROM setores_erp"))
                if n and not setor_que_nao_se_usa(n)}

    def _funcionarios_erp(self) -> dict[str, list[tuple[int, int]]]:
        """CPF -> [(número do funcionário, setor)], os cadastros ativos do ERP."""
        if not self.cache.pronto() or getattr(self.cache, "sem_funcionarios", True):
            return {}
        saida: dict[str, list] = {}
        for i, cpf, setor in self.cache.consulta("SELECT id, cpf, id_setor FROM funcionarios_erp"):
            saida.setdefault(cpf, []).append((i, int(setor or 0)))
        return saida

    def _lido_em(self) -> dt.datetime | None:
        info = getattr(self.cache, "info", None) or {}
        try:
            return dt.datetime.fromisoformat(info.get("banco_copia") or info.get("extraido_em") or "")
        except ValueError:
            return None

    @staticmethod
    def _laticinio(con) -> set[str]:
        """Os CPFs dos extratos da Laticínio (matriz e filiais), de todos os meses enviados."""
        return {r[0] for r in con.execute(
            "SELECT DISTINCT p->>'cpf' FROM rh_extratos x, jsonb_array_elements(x.dados->'pessoas') p "
            "WHERE x.documento LIKE %s", [LATICINIO + "%"]).fetchall()}

    @staticmethod
    def _respostas(con) -> dict[str, dict]:
        """A última troca no ERP que o coletor respondeu, por CPF (para o setor do ERP depois da última leitura)."""
        return {r[1]: _linha(r) for r in con.execute(
            f"SELECT DISTINCT ON (cpf) {', '.join(CAMPOS)} FROM rh_trocas_setor WHERE destino = 'erp' AND "
            "gravado_em IS NOT NULL AND (situacao IN ('gravado', 'ja_estava') OR setor_lido IS NOT NULL) "
            "ORDER BY cpf, gravado_em DESC, id DESC").fetchall()}

    def _ligacoes(self, con) -> dict[str, dict]:
        """CPF -> como a troca de setor dele funciona: {"destino": "erp", "id_funcionario", "id_setor", "setor"} ou
        {"destino": "bi", "motivo"} (quem é da Laticínio sem um cadastro ativo único)."""
        lat = self._laticinio(con)
        if not lat:
            return {}
        func = self._funcionarios_erp()
        nomes = {i: nome_prazo(n) for i, n in self.cache.consulta("SELECT id, nome FROM setores_erp")} if func else {}
        respostas = self._respostas(con) if func else {}
        lido_em = self._lido_em()
        saida = {}
        for cpf in lat:
            cad = func.get(cpf, [])
            if not func:
                saida[cpf] = {"destino": "erp", "indisponivel": SEM_DADOS_DO_ERP}
                continue
            if len(cad) != 1:
                saida[cpf] = {"destino": "bi", "motivo": SO_NO_BI["varios" if cad else "sem_cadastro"]}
                continue
            funcionario, setor = cad[0]
            r = respostas.get(cpf)  # o coletor respondeu depois da última leitura: vale o que ele achou ou gravou
            if r and r["id_funcionario"] == funcionario and (lido_em is None or dt.datetime.fromisoformat(
                    r["gravado_em"]) >= lido_em):
                setor = r["id_setor_novo"] if r["situacao"] in ("gravado", "ja_estava") else r["setor_lido"]
            saida[cpf] = {"destino": "erp", "id_funcionario": funcionario, "id_setor": setor,
                          "setor": nomes.get(setor) or None}
        return saida

    # --- a página ----------------------------------------------------------------------------------------------------
    def para_a_pagina(self, usuario: dict) -> dict:
        """O que a troca de setor da página precisa: quem pode gravar no ERP, os setores do ERP, como cada pessoa da
        Laticínio troca (as outras trocam só no BI) e a última troca de cada pessoa e campo, com a situação."""
        if not self.ativo:
            return {"ativo": False, "aviso": AVISO_PC}
        with self.banco.conexao() as con:
            ligacoes = self._ligacoes(con)
            ultimas = [_linha(r) for r in con.execute(
                f"SELECT DISTINCT ON (cpf, campo) {', '.join(CAMPOS)} FROM rh_trocas_setor "
                "ORDER BY cpf, campo, id DESC").fetchall()]
        pessoas: dict[str, dict] = {}
        for cpf, lig in ligacoes.items():
            pessoas[cpf] = {k: v for k, v in lig.items() if k != "id_funcionario"}
        for u in ultimas:
            p = pessoas.setdefault(u["cpf"], {"destino": "bi"})
            p.setdefault("ultimas", {})[u["campo"]] = {
                k: u[k] for k in ("id", "antes", "novo", "destino", "situacao", "pedido_em", "pedido_por_nome",
                                  "resolvido_em", "setor_lido_nome", "codigo", "erro", "tentativas")}
        indisponivel = self._indisponivel()
        return {"ativo": True, "pode_erp": self.pode(usuario), "admin": eh_admin(usuario), "indisponivel": indisponivel,
                "setores_erp": sorted(set(self._setores_erp().values())), "pessoas": pessoas,
                "so_no_bi": SO_NO_BI["outra_empresa"]}

    # --- o pedido ----------------------------------------------------------------------------------------------------
    def pedir(self, usuario: dict, itens) -> dict:
        """itens: [{cpf, campo ("setor" ou "grupo"), antes (o que a página mostrava), novo}]. Tudo numa transação: um
        item que não passa não deixa gravar nenhum. A aba e o setor de quem não é da Laticínio mudam no BI na hora; o
        setor de quem é vira um pedido ao coletor. Sem a permissão para o ERP -> PermissionError; o resto -> ValueError.
        Devolve quantas trocas ficaram feitas no BI e quantas foram pedidas ao ERP."""
        if not self.ativo:
            raise ValueError(AVISO_PC)
        if not isinstance(itens, list) or not itens or len(itens) > MAX_ITENS:
            raise ValueError("nada para trocar")
        pedidos = []
        for it in itens:
            if not isinstance(it, dict) or it.get("campo") not in ("setor", "grupo"):
                raise ValueError("troca inválida")
            cpf = "".join(c for c in str(it.get("cpf") or "") if c.isdigit())
            if len(cpf) != 11:
                raise ValueError("CPF inválido")
            novo = _texto(it.get("novo"))
            if not novo:
                raise ValueError("escolha o novo setor" if it["campo"] == "setor" else "escolha a nova aba")
            if len(novo) > 120:
                raise ValueError("o nome passou de 120 letras")
            pedidos.append((cpf, it["campo"], _texto(it.get("antes")), novo))
        if len({(c, k) for c, k, _, _ in pedidos}) != len(pedidos):
            raise ValueError("a mesma troca veio duas vezes")
        feitos = no_erp = 0
        setores = None
        with self.banco.conexao() as con:
            ligacoes = self._ligacoes(con)
            for cpf, campo, antes, novo in pedidos:
                con.execute("SELECT pg_advisory_xact_lock(%s::int, hashtext(%s))", [TRAVA, cpf])
                nome = con.execute(
                    "SELECT p->>'nome' FROM rh_extratos x, jsonb_array_elements(x.dados->'pessoas') p "
                    "WHERE p->>'cpf' = %s ORDER BY x.competencia DESC LIMIT 1", [cpf]).fetchone()
                if not nome:
                    raise ValueError("essa pessoa não está em nenhum extrato enviado")
                nome = _texto(nome[0]) or cpf
                atual = con.execute(f"SELECT {campo} FROM rh_cadastro WHERE cpf = %s", [cpf]).fetchone()
                atual = _texto(atual[0]) if atual else ""
                if atual != antes:
                    raise ValueError(f"{nome}: {MUDOU}")
                if novo == atual:
                    continue
                lig = ligacoes.get(cpf, {"destino": "bi"})
                if campo == "setor" and lig["destino"] == "erp":
                    if lig.get("indisponivel"):
                        raise ValueError(f"{nome}: o setor vai para o Magis, e agora não dá: {lig['indisponivel']}.")
                    if not self.pode(usuario):
                        raise PermissionError(SEM_PERMISSAO)
                    falta = self._indisponivel()
                    if falta:
                        raise ValueError(f"Não deu para pedir a troca no Magis: {falta}.")
                    if setores is None:
                        setores = {n: i for i, n in self._setores_erp().items()}
                    if novo not in setores:
                        raise ValueError(f"{nome}: escolha um dos setores que existem no Magis")
                    if con.execute("SELECT 1 FROM rh_trocas_setor WHERE cpf = %s AND situacao = 'aguardando'",
                                   [cpf]).fetchone():
                        raise ValueError(f"{nome}: já há uma troca de setor em andamento no Magis")
                    id_ = con.execute(
                        "INSERT INTO rh_trocas_setor (cpf, nome, campo, antes, novo, destino, id_funcionario, "
                        "id_setor_antes, id_setor_novo, situacao, pedido_em, pedido_por, pedido_por_nome) VALUES "
                        "(%s, %s, 'setor', %s, %s, 'erp', %s, %s, %s, 'aguardando', %s, "
                        "(SELECT id FROM usuarios WHERE id = %s), %s) RETURNING id",
                        [cpf, nome, antes or None, novo, lig["id_funcionario"], lig["id_setor"], setores[novo],
                         self._agora(), usuario["id"], usuario["nome"]]).fetchone()[0]
                    log.info("%s pediu a troca de setor %s no ERP: %s, %s -> %s", usuario["login"], id_, nome,
                             lig.get("setor") or "sem setor", novo)
                    no_erp += 1
                    continue
                con.execute(
                    f"INSERT INTO rh_cadastro (cpf, nome, {campo}, atualizado_por_nome) VALUES (%s, %s, %s, %s) "
                    f"ON CONFLICT (cpf) DO UPDATE SET {campo} = excluded.{campo}, atualizado_em = now(), "
                    "atualizado_por_nome = excluded.atualizado_por_nome", [cpf, nome, novo, usuario["nome"]])
                con.execute(
                    "INSERT INTO rh_trocas_setor (cpf, nome, campo, antes, novo, destino, situacao, pedido_em, "
                    "pedido_por, pedido_por_nome) VALUES (%s, %s, %s, %s, %s, 'bi', 'feito', %s, "
                    "(SELECT id FROM usuarios WHERE id = %s), %s)",
                    [cpf, nome, campo, antes or None, novo, self._agora(), usuario["id"], usuario["nome"]])
                log.info("%s trocou %s de %s no BI: %s -> %s", usuario["login"], "o setor" if campo == "setor" else "a aba",
                         nome, antes or "vazio", novo)
                feitos += 1
        return {"feitos": feitos, "no_erp": no_erp}

    # --- a configuração ----------------------------------------------------------------------------------------------
    def configuracao(self, usuarios: list[dict], cfg: dict | None = None) -> dict:
        """Para o administrador: quem está marcado e as pessoas que podem ser marcadas (as que têm a página)."""
        pessoas = [{"id": u["id"], "nome": u["nome"], "login": u["login"], "admin": u["papel"] == "admin"}
                   for u in usuarios
                   if u["ativo"] and (u["papel"] == "admin" or "custo_pessoal" in (u["paginas"] or []))]
        return {"config": cfg or self.config.atual(), "ativo": self.ativo, "pessoas": pessoas}
