"""Usuários, senhas e sessões do painel: quem entra, quais páginas cada pessoa vê e de quais vendedores.

Papéis: cada usuário é administrador ou visualizador. O administrador vê todas as páginas e todos os vendedores,
mexe nas configurações das páginas e cuida do cadastro (tela Usuários). O visualizador vê só as páginas liberadas
para ele e, nelas, só os vendedores do acesso dele. Ser administrador não dá acesso à agenda nem às tarefas dos
outros: cada pessoa só vê as atividades e as tarefas de que faz parte (bi/agenda.py e bi/tarefas.py).

Páginas: Metas, Projeções, Sugestão de Metas, Premiações, Devoluções, Assistente, Gestão, Reavaliação de Crédito,
Manejo da Base, CRM e Inadimplência. O administrador escolhe na tela Usuários as páginas de cada visualizador (ao
menos uma); as páginas Metas, Premiações e Manejo da Base também ligam e desligam, por pessoa, na configuração da
própria página, e ninguém fica sem nenhuma. Página não liberada não abre: o servidor responde que o acesso não
inclui a página. A agenda, as tarefas, o sino e o Google Agenda ficam na Gestão: só quem tem essa página usa. A
mudança vale na hora, sem sair e entrar de novo: o acesso é conferido a cada pedido. O visualizador sem nenhuma
página gravada (cadastro de antes de existir essa escolha) vê só Metas.

Vendedores do acesso: para cada visualizador, o administrador escolhe na tela Usuários quais vendedores ele vê, e a
escolha vale em todas as páginas dele (também no Assistente, na API pública e no Crédito):
- Todos: sem limite.
- Só as equipes marcadas (ES, BA ou Edir; ao menos uma): todos os vendedores dessas equipes, inclusive os que
  entrarem nelas depois, porque fica guardada a equipe, não a lista de vendedores.
- Só alguns: os vendedores marcados (ao menos um); vendedor novo não entra sozinho.
O visualizador que ainda não teve os vendedores escolhidos não vê nenhum vendedor, até o administrador escolher; é
o caso de quem era administrador e passou a visualizador. Pela tela Usuários, o servidor recusa salvar o
visualizador com essa escolha em branco. O administrador vê todos, sem escolha.

O que é próprio de cada página: três páginas têm escolhas a mais, feitas na configuração da página, não em Usuários:
- Metas: as abas que a pessoa vê. O visualizador novo fica sem aba nenhuma até o administrador escolher em Metas ›
  Configurar. A aba liberada em que ele não tem nenhum vendedor do acesso fica escondida.
- Premiações: as abas e os quadros de supervisor. Quem ainda não teve nada escolhido não vê nenhuma aba; sem a aba
  Supervisores, não vê quadro de supervisor.
- Manejo da Base: quem pode justificar os clientes. Só o visualizador que tem a página e essa marca justifica; o
  administrador não justifica: dá o veredito.
Dentro dessas páginas, os vendedores continuam sendo os do acesso, da tela Usuários.

Sessão: entra-se com usuário e senha. O acesso dura até 12 horas (sem marcar nada, ele é só daquela sessão do
navegador, que pode esquecê-lo ao ser fechado); marcando "Manter conectado neste aparelho", 30 dias. O tempo conta
do login e não se renova com o uso: passado o prazo, o painel pede o login de novo. Trocar a senha, ser desativado
ou ser excluído derruba na hora o acesso aberto nos outros aparelhos. Quem troca a própria senha continua conectado
no aparelho em que trocou; quando o administrador troca a senha de outra pessoa, ela cai em todos os aparelhos. O
usuário desativado não entra. Mudar só o nome, o usuário, as páginas ou os vendedores não derruba ninguém.

Aplicativos conectados: outro aplicativo pode ler a página Gestão em nome da pessoa (API pública, só leitura). Ele
entra com o usuário e a senha dela e recebe uma chave própria, uma por aplicativo; só quem tem a página Gestão
recebe. A chave vale 90 dias por padrão (o servidor pode estar configurado com outro prazo). Entrar de novo pelo
mesmo aplicativo troca a chave, e a anterior para de valer. Cada pessoa tem até 10 aplicativos conectados: o 11º
desconecta o mais antigo. A pessoa vê os aplicativos conectados dela e desconecta o que quiser. Trocar a senha, ser
desativado ou ser excluído desconecta todos. O aplicativo vê o mesmo que a pessoa: a Gestão, com os vendedores do
acesso dela, conferidos a cada pedido.

Cadastro: só o administrador cria, altera e exclui usuários (tela Usuários). O usuário (login) tem de 3 a 40
caracteres: letras minúsculas sem acento, números, ponto, hífen ou sublinhado, sem espaço, e não se repete. A senha
tem pelo menos 6 caracteres. O visualizador precisa de ao menos uma página. Sempre fica pelo menos um administrador
ativo, e o administrador não tira de si mesmo o papel de administrador nem se desativa (pede a outro). Cada pessoa
troca a própria senha informando a atual.
Desativar: a pessoa não entra mais, mas nada dela é apagado (ela continua nas tarefas e atividades). Excluir: apaga
o usuário e, junto, as conversas dele no Assistente, as atividades e as tarefas que ele criou (somem para todos os
participantes), as subtarefas em que ele era o responsável, os avisos dele e as contas Google que conectou. As
campanhas que ele criou na Gestão ficam.

Notas técnicas: tabela usuarios no PostgreSQL (bi/migracoes/002_usuarios.sql); escopo, os vendedores do acesso
(migração 040); coluna premiacoes (041; a chave "comissao", os quadros da aba Comissão, veio depois sem migração:
sem ela, os três); coluna manejo (044); chaves_api (039; docs/api_publica.md).
- Senha: PBKDF2-SHA256 com sal próprio; o banco nunca guarda a senha em si. O login que não existe demora o mesmo
  para responder, para a resposta não revelar quais logins existem.
- Sessão: cookie assinado (HMAC, com o segredo da tabela parametros) com o id do usuário, a validade e o contador de
  sessão do usuário. Trocar a senha ou desativar o usuário muda o contador, e excluir apaga o id: é isso que derruba
  as sessões abertas. Um login excluído e recriado ganha outro id: os cookies antigos não servem.
- Chave da API pública: o banco guarda só o hash; a chave vale até vencer, até a pessoa desconectar o aplicativo e só
  com o mesmo contador de sessão do login (a mesma regra que derruba os cookies).
- Tentativas de login (LimiteTentativas): depois de 5 senhas erradas no mesmo login, ou 20 do mesmo endereço, em 15
  minutos, é preciso esperar; o login do site e o da API pública contam juntos. API pública (LimiteApi): 30 pedidos
  por minuto por chave e 3 pedidos ao mesmo tempo, somando todas as chaves.
- Gravações: uma de cada vez (trava no banco), conferindo tudo antes de gravar. As da configuração de uma página
  podem entrar na transação de quem chama (con), para gravar junto com as regras da página.
"""
from __future__ import annotations

import base64
import collections
import contextlib
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import unicodedata

from .banco import Banco, hora
from .configuracao import GRUPOS_VENDEDOR, VISOES

PAPEIS = ("admin", "visualizador")
PAGINAS = {"metas": "Metas", "projecoes": "Projeções", "sugestao": "Sugestão de Metas", "premiacoes": "Premiações",
           "devolucoes": "Devoluções", "assistente": "Assistente", "gestao": "Gestão", "credito": "Reavaliação de Crédito",
           "manejo": "Manejo da Base", "crm": "CRM", "inadimplencia": "Inadimplência",
           "custo_pessoal": "Custo Pessoal", "sincronizacao": "Sincronização"}
PAGINAS_PADRAO = ["metas"]  # quem foi cadastrado antes de existir a escolha de páginas
# O setor do visualizador (bi/migracoes/056_usuarios_setor.sql): decide o que a Gestão mostra a ele. No Comercial, a
# equipe de vendedores; no RH, a agenda e os prazos das entregas da folha. O administrador vê todos os setores.
SETORES = {"comercial": "Comercial", "rh": "RH"}
SETOR_PADRAO = "comercial"
# Os vendedores do acesso (bi/migracoes/040_acesso_vendedores.sql): todos / os das equipes marcadas / só alguns.
MODOS_ESCOPO = ("todos", "equipes", "alguns")
EQUIPES = tuple(g for g in GRUPOS_VENDEDOR if g != "OCULTO")  # as que dá para marcar (OCULTO só em "todos")
COOKIE = "mv_sessao"
DURACAO_SESSAO = 12 * 3600            # sem "manter conectado"
DURACAO_LEMBRAR = 30 * 24 * 3600      # com "manter conectado"
ITERACOES = 600_000
SENHA_MINIMA = 6
TRAVA_CADASTRO = 7_240_102  # pg_advisory_xact_lock: duas gravações no cadastro não se misturam
_LOGIN_VALIDO = re.compile(r"^[a-z0-9._-]{3,40}$")
_COLUNAS = ("id, login, nome, papel, ativo, senha, sessao, paginas, visoes, escopo, premiacoes, manejo, setor, "
            "criado_em, ultimo_acesso")
_COLUNAS_U = ", ".join("u." + c.strip() for c in _COLUNAS.split(","))  # as mesmas, numa consulta com outra tabela
_N_COLUNAS = len(_COLUNAS.split(","))
# API pública: "bimv_" + secrets.token_urlsafe(32) (43 caracteres). O formato é conferido antes de ir ao banco.
PREFIXO_CHAVE = "bimv_"
_CHAVE_VALIDA = re.compile(r"^bimv_[A-Za-z0-9_-]{43}$")
MAX_CHAVES = 10       # aplicativos conectados por pessoa; o 11º desconecta o mais antigo
MAX_APLICATIVO = 60   # o nome que o outro aplicativo manda (aparece em "Aplicativos conectados")
_MANTEM = object()   # salvar() sem a chave "escopo": os vendedores do acesso ficam como estavam


# --- senhas ---------------------------------------------------------------------------------
def gerar_hash(senha: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, ITERACOES)
    return f"pbkdf2_sha256${ITERACOES}${base64.b64encode(sal).decode()}${base64.b64encode(h).decode()}"


def confere_senha(senha: str, guardado: str) -> bool:
    try:
        _alg, n, sal, h = guardado.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), base64.b64decode(sal), int(n))
        return hmac.compare_digest(calc, base64.b64decode(h))
    except (ValueError, TypeError):
        return False


# Usado quando o login não existe, para a resposta demorar o mesmo e não revelar quais logins existem.
_HASH_FALSO = gerar_hash(secrets.token_hex(8))


def _valida_senha(senha: str) -> str:
    if not isinstance(senha, str) or len(senha) < SENHA_MINIMA:
        raise ValueError(f"a senha precisa ter pelo menos {SENHA_MINIMA} caracteres")
    return senha


def _hash_chave(chave: str) -> str:
    """O que o banco guarda da chave da API: dá para conferir uma chave recebida, não para descobrir a chave. A chave
    tem 256 bits aleatórios, então um SHA-256 simples basta (a conta demorada é para senhas, que se adivinham)."""
    return hashlib.sha256(chave.encode()).hexdigest()


def _valida_aplicativo(nome) -> str:
    """O nome do outro aplicativo, que aparece no menu "Aplicativos conectados" da pessoa: até 60 caracteres, sem
    caracteres invisíveis ou de controle (espaços repetidos viram um)."""
    nome = " ".join(nome.split()) if isinstance(nome, str) else ""
    if not nome or len(nome) > MAX_APLICATIVO:
        raise ValueError(f"informe o nome do aplicativo, com até {MAX_APLICATIVO} caracteres")
    if any(unicodedata.category(c).startswith("C") for c in nome):
        raise ValueError("o nome do aplicativo tem caracteres inválidos")
    return nome


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def _de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


# --- usuários -------------------------------------------------------------------------------
def _usuario(linha) -> dict:
    """Linha da tabela usuarios -> o dicionário que o resto do código usa (com a senha; para a página, publico())."""
    (id_, login, nome, papel, ativo, senha, sessao, paginas, visoes, escopo, premiacoes, manejo, setor, criado,
     ultimo) = linha
    return {"id": id_, "login": login, "nome": nome, "papel": papel, "ativo": ativo, "senha": senha, "sessao": sessao,
            "paginas": paginas, "visoes": visoes, "escopo": escopo, "premiacoes": premiacoes, "manejo": manejo,
            "setor": setor, "criado_em": hora(criado), "ultimo_acesso": hora(ultimo)}


def _valida_escopo(escopo, nome: str) -> dict:
    """Os vendedores que o visualizador vê em todas as páginas, como vieram da tela Usuários -> o que o banco guarda:
    {"modo": "todos"} | {"modo": "equipes", "equipes": [...]} (na ordem de EQUIPES) | {"modo": "alguns",
    "vendedores": [...]} (sem repetir, em ordem). Levanta ValueError com a explicação."""
    modo = escopo.get("modo") if isinstance(escopo, dict) else None
    if modo not in MODOS_ESCOPO:
        raise ValueError(f"escolha quais vendedores {nome} vê")
    if modo == "todos":
        return {"modo": "todos"}
    if modo == "equipes":
        equipes = escopo.get("equipes") or []
        if not isinstance(equipes, list) or any(e not in EQUIPES for e in equipes):
            raise ValueError(f"equipe inválida para {nome}")
        if not equipes:
            raise ValueError(f"marque ao menos uma equipe para {nome}, ou escolha outra opção")
        return {"modo": "equipes", "equipes": [e for e in EQUIPES if e in equipes]}
    vendedores = escopo.get("vendedores") or []
    if not isinstance(vendedores, list) or any(isinstance(v, bool) or not isinstance(v, (int, str)) for v in vendedores):
        raise ValueError(f"vendedor inválido para {nome}")
    try:
        vendedores = sorted({int(v) for v in vendedores})
    except ValueError:
        raise ValueError(f"vendedor inválido para {nome}") from None
    if not vendedores:
        raise ValueError(f"marque ao menos um vendedor para {nome}, ou escolha outra opção")
    if any(v < 0 for v in vendedores):
        raise ValueError(f"vendedor inválido para {nome}")
    return {"modo": "alguns", "vendedores": vendedores}


def _paginas_de(u: dict) -> list[str]:
    return [p for p in PAGINAS if p in (u.get("paginas") or PAGINAS_PADRAO)]


def _com_pagina(u: dict, pagina: str, ve: bool) -> list[str]:
    """Páginas do usuário depois de ligar ou desligar uma delas na configuração da página."""
    paginas = [p for p in PAGINAS if (p in _paginas_de(u) and p != pagina) or (p == pagina and ve)]
    if not paginas:
        raise ValueError(f"{u['nome']} ficaria sem nenhuma página; libere outra em Usuários antes")
    return paginas


def publico(u: dict) -> dict:
    """O que a página pode ver de um usuário (sem a senha nem o contador de sessão). escopo: os vendedores do acesso
    (None: administrador, ou visualizador ainda sem vendedores escolhidos). premiacoes: as abas, os supervisores e os
    quadros da Comissão ("comissao"; sem a chave, os três) da página Premiações (None: administrador, ou visualizador
    ainda sem nada escolhido). manejo: se a pessoa pode
    justificar no Manejo da Base (None: administrador, ou visualizador que só consulta). setor: o do visualizador
    (None: administrador, que vê todos)."""
    admin = u["papel"] == "admin"
    return {
        "id": u["id"], "login": u["login"], "nome": u["nome"], "papel": u["papel"], "ativo": u["ativo"],
        "visoes": None if admin else list(u.get("visoes") or []),
        "paginas": None if admin else _paginas_de(u),
        "escopo": None if admin else u.get("escopo"),
        "premiacoes": None if admin else u.get("premiacoes"),
        "manejo": None if admin else u.get("manejo"),
        "setor": None if admin else (u.get("setor") or SETOR_PADRAO),
        "criado_em": u.get("criado_em"), "ultimo_acesso": u.get("ultimo_acesso"),
    }


class Usuarios:
    def __init__(self, banco: Banco):
        self.banco = banco
        self._segredo_lido: bytes | None = None

    def _segredo(self) -> bytes:
        """Chave que assina os cookies de sessão; criada no primeiro uso do banco."""
        if self._segredo_lido is None:
            with self.banco.conexao() as con:
                con.execute("INSERT INTO parametros (chave, valor) VALUES ('segredo_sessao', %s) ON CONFLICT DO NOTHING",
                            [secrets.token_hex(32)])
                valor = con.execute("SELECT valor FROM parametros WHERE chave = 'segredo_sessao'").fetchone()[0]
            self._segredo_lido = bytes.fromhex(valor)
        return self._segredo_lido

    @staticmethod
    def _buscar(con, onde: str = "", parametros=()) -> list[dict]:
        return [_usuario(r) for r in con.execute(f"SELECT {_COLUNAS} FROM usuarios {onde}", parametros)]

    def _um(self, onde: str, parametros) -> dict | None:
        with self.banco.conexao() as con:
            achados = self._buscar(con, onde, parametros)
        return achados[0] if achados else None

    # --- leitura ---------------------------------------------------------------------------
    def vazio(self) -> bool:
        with self.banco.conexao() as con:
            return not con.execute("SELECT EXISTS (SELECT 1 FROM usuarios)").fetchone()[0]

    def listar(self) -> list[dict]:
        with self.banco.conexao() as con:
            usuarios = self._buscar(con)
        return sorted((publico(u) for u in usuarios), key=lambda u: (u["papel"] != "admin", u["nome"].lower()))

    def obter(self, login: str) -> dict | None:
        u = self._um("WHERE login = %s", [login])
        return publico(u) if u else None

    # --- login e sessão --------------------------------------------------------------------
    def _conferir(self, login: str, senha: str) -> dict | None:
        """A linha inteira da pessoa (com o contador de sessão), se a senha confere e ela está ativa. Um login que não
        existe demora o mesmo (_HASH_FALSO), para a resposta não revelar quais logins existem."""
        login = (login or "").strip().lower()
        u = self._um("WHERE login = %s", [login])
        # A conta da senha é demorada de propósito: fica fora da transação.
        if not confere_senha(senha or "", u["senha"] if u else _HASH_FALSO) or not u or not u["ativo"]:
            return None
        return u

    def autenticar(self, login: str, senha: str) -> dict | None:
        u = self._conferir(login, senha)
        if not u:
            return None
        with self.banco.conexao() as con:
            linha = con.execute("UPDATE usuarios SET ultimo_acesso = now() WHERE id = %s RETURNING ultimo_acesso",
                                [u["id"]]).fetchone()
        return publico({**u, "ultimo_acesso": hora(linha[0]) if linha else u["ultimo_acesso"]})

    def criar_sessao(self, id_: int, lembrar: bool = False) -> tuple[str, int]:
        """Devolve o valor do cookie e a validade em segundos."""
        duracao = DURACAO_LEMBRAR if lembrar else DURACAO_SESSAO
        u = self._um("WHERE id = %s", [id_])
        if not u:
            raise ValueError("usuário não encontrado")
        corpo = _b64(json.dumps({"u": id_, "s": u["sessao"], "e": int(time.time()) + duracao, "l": lembrar}).encode())
        assinatura = _b64(hmac.new(self._segredo(), corpo.encode(), hashlib.sha256).digest())
        return f"{corpo}.{assinatura}", duracao

    def da_sessao(self, cookie: str | None) -> dict | None:
        """Usuário dono do cookie, se a assinatura confere, não venceu e o usuário segue ativo."""
        if not cookie or "." not in cookie or not cookie.isascii():
            return None
        corpo, assinatura = cookie.rsplit(".", 1)
        esperado = _b64(hmac.new(self._segredo(), corpo.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(assinatura, esperado):
            return None
        try:
            d = json.loads(_de_b64(corpo))
        except ValueError:
            return None
        id_ = d.get("u")
        if d.get("e", 0) < time.time() or type(id_) is not int:  # os cookies de antes do banco levavam o login
            return None
        u = self._um("WHERE id = %s", [id_])
        if not u or not u["ativo"] or u["sessao"] != d.get("s"):
            return None
        return {**publico(u), "lembrar": bool(d.get("l"))}

    # --- chaves da API pública -------------------------------------------------------------
    def criar_chave(self, login: str, senha: str, aplicativo: str, dias: int) -> dict | None:
        """O login de outro aplicativo (POST /api/v1/entrar): confere a senha como o login do site e devolve a chave nova
        da pessoa nesse aplicativo ({chave, id, aplicativo, criada_em, expira_em, usuario}); a chave anterior do mesmo
        aplicativo, se havia, para de valer. None: senha errada ou pessoa inativa. Só quem tem a página Gestão recebe
        chave (PermissionError). A chave sai daqui uma vez: o banco guarda só o hash."""
        aplicativo = _valida_aplicativo(aplicativo)
        u = self._conferir(login, senha)
        if not u:
            return None
        if "gestao" not in paginas_permitidas(publico(u)):
            raise PermissionError("seu acesso não inclui a página Gestão")
        chave = PREFIXO_CHAVE + secrets.token_urlsafe(32)
        with self.banco.conexao() as con:
            # A senha foi conferida com a linha lida antes da conta demorada. Se a senha mudou (ou a pessoa foi
            # desativada) nesse meio-tempo, a chave não pode nascer com o contador novo e sobreviver à troca.
            agora = con.execute("SELECT sessao, ativo FROM usuarios WHERE id = %s FOR UPDATE", [u["id"]]).fetchone()
            if agora != (u["sessao"], True):
                return None
            con.execute("UPDATE usuarios SET ultimo_acesso = now() WHERE id = %s", [u["id"]])
            # as chaves mortas da pessoa saem (vencidas ou de antes de uma troca de senha)
            con.execute("DELETE FROM chaves_api WHERE usuario = %s AND (expira_em <= now() OR sessao <> %s)",
                        [u["id"], u["sessao"]])
            id_, criada, expira = con.execute(
                "INSERT INTO chaves_api (usuario, aplicativo, hash, sessao, expira_em) "
                "VALUES (%s, %s, %s, %s, now() + make_interval(days => %s)) "
                "ON CONFLICT (usuario, aplicativo) DO UPDATE SET hash = EXCLUDED.hash, sessao = EXCLUDED.sessao, "
                "criada_em = now(), usada_em = NULL, expira_em = EXCLUDED.expira_em RETURNING id, criada_em, expira_em",
                [u["id"], aplicativo, _hash_chave(chave), u["sessao"], int(dias)]).fetchone()
            con.execute("DELETE FROM chaves_api WHERE id IN (SELECT id FROM chaves_api WHERE usuario = %s "
                        "ORDER BY criada_em DESC, id DESC OFFSET %s)", [u["id"], MAX_CHAVES])
        return {"chave": chave, "id": id_, "aplicativo": aplicativo, "criada_em": hora(criada),
                "expira_em": hora(expira), "usuario": {k: u[k] for k in ("id", "login", "nome", "papel")}}

    def da_chave(self, chave: str | None) -> tuple[dict, dict] | None:
        """A pessoa dona da chave, como a página a vê (publico), e a chave {id, aplicativo, criada_em, expira_em}, se a
        chave não venceu, a pessoa está ativa e o contador de sessão dela é o mesmo do login. Chave fora do formato nem
        chega ao banco. O "último uso" é gravado no máximo a cada 5 minutos."""
        if not isinstance(chave, str) or not _CHAVE_VALIDA.match(chave):
            return None
        with self.banco.conexao() as con:
            linha = con.execute(
                f"SELECT {_COLUNAS_U}, c.id, c.aplicativo, c.criada_em, c.expira_em FROM chaves_api c "
                "JOIN usuarios u ON u.id = c.usuario "
                "WHERE c.hash = %s AND c.expira_em > now() AND c.sessao = u.sessao AND u.ativo",
                [_hash_chave(chave)]).fetchone()
            if not linha:
                return None
            id_, aplicativo, criada, expira = linha[_N_COLUNAS:]
            con.execute("UPDATE chaves_api SET usada_em = now() WHERE id = %s AND "
                        "(usada_em IS NULL OR usada_em < now() - interval '5 minutes')", [id_])
        return publico(_usuario(linha[:_N_COLUNAS])), {"id": id_, "aplicativo": aplicativo, "criada_em": hora(criada),
                                                       "expira_em": hora(expira)}

    def chaves(self, id_usuario: int) -> list[dict]:
        """Os aplicativos conectados da pessoa (as chaves que ainda valem), do mais novo para o mais antigo."""
        with self.banco.conexao() as con:
            linhas = con.execute(
                "SELECT c.id, c.aplicativo, c.criada_em, c.usada_em, c.expira_em FROM chaves_api c "
                "JOIN usuarios u ON u.id = c.usuario "
                "WHERE c.usuario = %s AND c.expira_em > now() AND c.sessao = u.sessao "
                "ORDER BY c.criada_em DESC, c.id DESC", [id_usuario]).fetchall()
        return [{"id": i, "aplicativo": a, "criada_em": hora(c), "usada_em": hora(us), "expira_em": hora(e)}
                for i, a, c, us, e in linhas]

    def revogar_chave(self, id_usuario: int, id_) -> bool:
        """Desconecta um aplicativo da pessoa (apaga a chave dele). False: não achou (já apagada ou de outra pessoa)."""
        try:
            id_ = int(id_)
        except (TypeError, ValueError):
            return False
        with self.banco.conexao() as con:
            return con.execute("DELETE FROM chaves_api WHERE id = %s AND usuario = %s",
                               [id_, id_usuario]).rowcount > 0

    # --- cadastro --------------------------------------------------------------------------
    @contextlib.contextmanager
    def _cadastro(self, con=None):
        """Transação para mudar o cadastro, com a trava (uma gravação de cada vez). Usa a de quem chamou, se vier:
        aí o commit é dela."""
        with (contextlib.nullcontext(con) if con is not None else self.banco.conexao()) as c:
            c.execute("SELECT pg_advisory_xact_lock(%s)", [TRAVA_CADASTRO])
            yield c

    def salvar(self, dados: dict, login_original: str | None = None, primeiro: bool = False) -> dict:
        """Cria (login_original vazio) ou altera um usuário: nome, login, senha, papel, páginas e os vendedores que vê
        (escopo, só do visualizador; a tela Usuários sempre manda, e None ali é "ainda não escolheu" -> ValueError;
        sem a chave, fica o que estava, e quem é novo fica sem vendedores). O que é próprio de uma página (as abas de
        Metas, as abas e os supervisores de Premiações) fica como está: muda na configuração da página. primeiro: só
        cria se ainda não existe nenhum usuário (o primeiro acesso). Levanta ValueError."""
        login = str(dados.get("login") or "").strip().lower()
        if not _LOGIN_VALIDO.match(login):
            raise ValueError("o usuário deve ter de 3 a 40 letras minúsculas, números, ponto, hífen ou sublinhado, sem espaço nem acento")
        nome = str(dados.get("nome") or "").strip()
        if not nome:
            raise ValueError("informe o nome")
        papel = dados.get("papel")
        if papel not in PAPEIS:
            raise ValueError("papel inválido")
        ativo = bool(dados.get("ativo", True))
        paginas = None
        escopo = _MANTEM
        setor = dados.get("setor") or None  # sem a chave, fica o que estava (quem é novo: o Comercial)
        if setor is not None and setor not in SETORES:
            raise ValueError("setor inválido")
        if papel != "admin":
            paginas = [p for p in PAGINAS if p in (dados.get("paginas") or [])]
            if not paginas:
                raise ValueError("escolha ao menos uma página para o visualizador")
            if "escopo" in dados:
                escopo = _valida_escopo(dados["escopo"], nome)
        senha = dados.get("senha") or None
        hash_senha = gerar_hash(_valida_senha(senha)) if senha else None  # demorado: antes da trava

        with self._cadastro() as con:
            usuarios = {u["login"]: u for u in self._buscar(con)}
            if primeiro and usuarios:
                raise ValueError("o administrador já foi criado; entre com usuário e senha")
            if login_original:
                if login_original not in usuarios:
                    raise ValueError("usuário não encontrado")
                if login != login_original and login in usuarios:
                    raise ValueError(f"já existe o usuário {login}")
                u = usuarios[login_original]
            else:
                if login in usuarios:
                    raise ValueError(f"já existe o usuário {login}")
                if not senha:
                    raise ValueError("informe a senha do novo usuário")
                u = {"sessao": 0, "escopo": None}
            if papel == "admin":
                escopo = None  # o administrador vê tudo
            elif escopo is _MANTEM:
                escopo = u["escopo"] if u.get("papel") == "visualizador" else None  # quem era administrador: escolher
            setor = setor or u.get("setor") or SETOR_PADRAO
            novo = {**u, "login": login, "nome": nome, "papel": papel, "ativo": ativo, "paginas": paginas,
                    "setor": setor}
            if hash_senha:
                novo["senha"] = hash_senha
            if login_original and (senha or (u["ativo"] and not ativo)):
                novo["sessao"] = u["sessao"] + 1  # derruba as sessões abertas
            outros = [v for k, v in usuarios.items() if k != login_original] + [novo]
            if usuarios and not any(v["papel"] == "admin" and v["ativo"] for v in outros):
                raise ValueError("precisa ficar pelo menos um administrador ativo")
            escopo_json = None if escopo is None else json.dumps(escopo)
            if login_original:
                linha = con.execute(
                    f"UPDATE usuarios SET login = %s, nome = %s, papel = %s, ativo = %s, paginas = %s::text[], "
                    f"escopo = %s::jsonb, setor = %s, senha = %s, sessao = %s WHERE id = %s RETURNING {_COLUNAS}",
                    [login, nome, papel, ativo, paginas, escopo_json, setor, novo["senha"], novo["sessao"],
                     u["id"]]).fetchone()
            else:
                # Sem abas de Metas até o administrador escolher em Metas › Configurar.
                linha = con.execute(
                    f"INSERT INTO usuarios (login, nome, papel, ativo, senha, paginas, visoes, escopo, setor) "
                    f"VALUES (%s, %s, %s, %s, %s, %s::text[], '{{}}', %s::jsonb, %s) RETURNING {_COLUNAS}",
                    [login, nome, papel, ativo, novo["senha"], paginas, escopo_json, setor]).fetchone()
        return publico(_usuario(linha))

    def definir_metas(self, mudancas: dict, con=None) -> None:
        """Pela configuração da página Metas: {login: {"ve": bool, "visoes": [ids]}}, as abas que a pessoa vê (os
        vendedores dentro delas são os do acesso, da tela Usuários). Confere tudo antes de gravar, para não salvar só
        metade."""
        with self._cadastro(con) as c:
            usuarios = {u["login"]: u for u in self._buscar(c)}
            novos = {}
            for login, m in (mudancas or {}).items():
                u = usuarios.get(login)
                if not u:
                    raise ValueError(f"usuário não encontrado: {login}")
                if u["papel"] == "admin":
                    continue  # administrador vê tudo
                visoes = [v for v in VISOES if v in (m.get("visoes") or [])]
                paginas = _com_pagina(u, "metas", bool(m["ve"])) if "ve" in m else _paginas_de(u)
                if "metas" in paginas and not visoes:
                    raise ValueError(f"marque ao menos uma aba para {u['nome']}, ou desligue a página")
                novos[u["id"]] = [visoes, paginas]
            for id_, (visoes, paginas) in novos.items():
                c.execute("UPDATE usuarios SET visoes = %s::text[], paginas = %s::text[] WHERE id = %s",
                          [visoes, paginas, id_])

    def definir_premiacoes(self, mudancas: dict, con=None) -> None:
        """Pela configuração da página Premiações: {login: {"ve": bool, "abas": [ids], "supervisores": [ids],
        "comissao": [ids]}}, as abas, os quadros de supervisor e os quadros da aba Comissão que a pessoa vê (os vendedores
        dentro deles são os do acesso, da tela Usuários). Sem a aba Supervisores, a lista de supervisores fica vazia; sem
        a aba Comissão, a dos quadros dela também; a Comissão por produto só fica junto da Comissão dos vendedores. Sem
        "comissao" no pedido, ficam os quadros que a pessoa já tinha (nenhum: os três). Confere tudo antes de gravar,
        para não salvar só metade."""
        from .premiacoes import ABAS, QUADROS_COMISSAO, SUPERVISORES  # só aqui: o módulo traz o cache junto

        if not isinstance(mudancas, dict):
            raise ValueError("mande o acesso de cada pessoa pelo login")
        with self._cadastro(con) as c:
            usuarios = {u["login"]: u for u in self._buscar(c)}
            novos = {}
            for login, m in (mudancas or {}).items():
                u = usuarios.get(login)
                if not u:
                    raise ValueError(f"usuário não encontrado: {login}")
                if u["papel"] == "admin":
                    continue  # administrador vê tudo
                m = m if isinstance(m, dict) else {}
                abas, supervisores = m.get("abas") or [], m.get("supervisores") or []
                if not isinstance(abas, list) or any(a not in ABAS for a in abas):
                    raise ValueError(f"aba das Premiações inválida para {u['nome']}")
                if not isinstance(supervisores, list) or any(s not in SUPERVISORES for s in supervisores):
                    raise ValueError(f"supervisor inválido para {u['nome']}")
                antes = (u.get("premiacoes") or {}).get("comissao")
                quadros = m["comissao"] if "comissao" in m else (antes or QUADROS_COMISSAO)
                if not isinstance(quadros, (list, tuple)) or any(q not in QUADROS_COMISSAO for q in quadros):
                    raise ValueError(f"quadro da Comissão inválido para {u['nome']}")
                abas = [a for a in ABAS if a in abas]
                supervisores = [s for s in SUPERVISORES if s in supervisores] if "supervisores" in abas else []
                quadros = [q for q in QUADROS_COMISSAO if q in quadros] if "comissao" in abas else []
                if "vendedores" not in quadros:  # o detalhe por produto é de uma linha da tabela dos vendedores
                    quadros = [q for q in quadros if q != "produtos"]
                paginas = _com_pagina(u, "premiacoes", bool(m["ve"])) if "ve" in m else _paginas_de(u)
                if "premiacoes" in paginas and not abas:
                    raise ValueError(f"marque ao menos uma aba das Premiações para {u['nome']}, ou desligue a página")
                if "premiacoes" in paginas and "supervisores" in abas and not supervisores:
                    raise ValueError(f"marque ao menos um supervisor para {u['nome']}, ou tire a aba Supervisores")
                if "premiacoes" in paginas and "comissao" in abas and not quadros:
                    raise ValueError(f"marque ao menos um quadro da Comissão para {u['nome']}, ou tire a aba Comissão")
                novos[u["id"]] = [json.dumps({"abas": abas, "supervisores": supervisores, "comissao": quadros}),
                                  paginas]
            for id_, (acesso, paginas) in novos.items():
                c.execute("UPDATE usuarios SET premiacoes = %s::jsonb, paginas = %s::text[] WHERE id = %s",
                          [acesso, paginas, id_])

    def definir_manejo(self, mudancas: dict, con=None) -> None:
        """Pela configuração da página Manejo da Base: {login: {"ve": bool, "justifica": bool}}, quem vê a página e
        quem pode justificar os clientes (os dos vendedores do acesso da pessoa, da tela Usuários). Sem "justifica",
        fica o que estava; quem não vê a página não justifica. Confere tudo antes de gravar, para não salvar só
        metade."""
        if not isinstance(mudancas, dict):
            raise ValueError("mande o acesso de cada pessoa pelo login")
        with self._cadastro(con) as c:
            usuarios = {u["login"]: u for u in self._buscar(c)}
            novos = {}
            for login, m in mudancas.items():
                u = usuarios.get(login)
                if not u:
                    raise ValueError(f"usuário não encontrado: {login}")
                if u["papel"] == "admin":
                    continue  # o administrador não justifica: dá o veredito
                m = m if isinstance(m, dict) else {}
                if "justifica" in m and not isinstance(m["justifica"], bool):
                    raise ValueError(f"diga se {u['nome']} pode justificar: sim ou não")
                paginas = _com_pagina(u, "manejo", bool(m["ve"])) if "ve" in m else _paginas_de(u)
                justifica = m["justifica"] if "justifica" in m else bool((u.get("manejo") or {}).get("justifica"))
                novos[u["id"]] = [json.dumps({"justifica": justifica and "manejo" in paginas}), paginas]
            for id_, (acesso, paginas) in novos.items():
                c.execute("UPDATE usuarios SET manejo = %s::jsonb, paginas = %s::text[] WHERE id = %s",
                          [acesso, paginas, id_])

    def excluir(self, login: str) -> None:
        """Apaga o usuário; as conversas dele no Assistente vão junto (o registro de uso fica, sem o vínculo). As
        campanhas que ele criou na Gestão ficam, sem dono: só os administradores passam a vê-las."""
        with self._cadastro() as con:
            usuarios = {u["login"]: u for u in self._buscar(con)}
            if login not in usuarios:
                raise ValueError("usuário não encontrado")
            if not any(v["papel"] == "admin" and v["ativo"] for k, v in usuarios.items() if k != login):
                raise ValueError("precisa ficar pelo menos um administrador ativo")
            con.execute("DELETE FROM usuarios WHERE id = %s", [usuarios[login]["id"]])

    def trocar_senha(self, login: str, atual: str, nova: str) -> None:
        u = self._um("WHERE login = %s", [login])
        if not u or not confere_senha(atual or "", u["senha"]):
            raise ValueError("a senha atual não confere")
        self.definir_senha(login, nova)

    def definir_senha(self, login: str, nova: str, nome: str | None = None) -> None:
        """Troca a senha (e reativa o usuário). Se o login não existe, cria um administrador."""
        h = gerar_hash(_valida_senha(nova))
        with self._cadastro() as con:
            if con.execute("UPDATE usuarios SET senha = %s, ativo = true, sessao = sessao + 1 WHERE login = %s "
                           "RETURNING id", [h, login]).fetchone():
                return
            if not _LOGIN_VALIDO.match(login):
                raise ValueError("usuário inválido: use de 3 a 40 letras minúsculas, números, ponto, hífen ou sublinhado")
            con.execute("INSERT INTO usuarios (login, nome, papel, senha) VALUES (%s, %s, 'admin', %s)",
                        [login, nome or login, h])


# --- permissões -----------------------------------------------------------------------------
def eh_admin(usuario: dict | None) -> bool:
    return bool(usuario) and usuario["papel"] == "admin"


def paginas_permitidas(usuario: dict) -> list[str]:
    return list(PAGINAS) if eh_admin(usuario) else list(usuario["paginas"])


def ve_equipe_comercial(usuario: dict) -> bool:
    """Se a Gestão da pessoa é a do Comercial (a equipe de vendedores): o administrador e o visualizador do Comercial.
    A do RH mostra só a agenda: os dados da equipe de vendas não são dela."""
    return eh_admin(usuario) or (usuario.get("setor") or SETOR_PADRAO) == "comercial"


def escopo_vendedores(usuario: dict) -> tuple[set[int] | None, set[str] | None]:
    """(vendedores, equipes) que a pessoa vê em todas as páginas, como as contas recebem: o acesso da tela Usuários.
    None = sem limite daquele lado: "todos" -> (None, None); "equipes" -> (None, {equipes}); "alguns" -> ({ids}, None).
    O visualizador ainda sem vendedores escolhidos não vê nenhum: (set(), None)."""
    if eh_admin(usuario):
        return None, None
    e = usuario.get("escopo")
    if not e:
        return set(), None
    if e["modo"] == "todos":
        return None, None
    if e["modo"] == "equipes":
        return None, set(e["equipes"])
    return set(e["vendedores"]), None


def visoes_permitidas(usuario: dict) -> list[str]:
    """As abas de Metas liberadas na configuração da página (as do administrador: todas)."""
    return list(VISOES) if eh_admin(usuario) else [v for v in VISOES if v in (usuario["visoes"] or [])]


def premiacoes_permitidas(usuario: dict) -> tuple[list[str] | None, list[str] | None]:
    """(abas, supervisores) da página Premiações liberados na configuração da página. None = sem limite (o
    administrador). O visualizador ainda sem nada escolhido não vê nenhuma aba: ([], [])."""
    if eh_admin(usuario):
        return None, None
    p = usuario.get("premiacoes") or {}
    return list(p.get("abas") or []), list(p.get("supervisores") or [])


def quadros_comissao_permitidos(usuario: dict) -> list[str] | None:
    """Os quadros da aba Comissão (bi/premiacoes.py QUADROS_COMISSAO) liberados na configuração da página. None = todos:
    o administrador e quem tem o acesso salvo antes dos quadros existirem (sem a chave "comissao")."""
    if eh_admin(usuario):
        return None
    quadros = (usuario.get("premiacoes") or {}).get("comissao")
    return list(quadros) if isinstance(quadros, list) else None


def pode_justificar(usuario: dict) -> bool:
    """Quem responde às sugestões do Manejo da Base: o visualizador que tem a página e a marca da configuração dela. O
    administrador não justifica: dá o veredito."""
    return (not eh_admin(usuario) and "manejo" in (usuario.get("paginas") or [])
            and bool((usuario.get("manejo") or {}).get("justifica")))


# --- tentativas de login --------------------------------------------------------------------
class LimiteTentativas:
    """Depois de muitas senhas erradas seguidas, faz esperar alguns minutos (por login e por endereço)."""

    JANELA = 15 * 60
    LIMITES = {"login": 5, "ip": 20}

    def __init__(self):
        self._falhas: dict[str, collections.deque] = collections.defaultdict(collections.deque)
        self._trava = threading.Lock()

    def _limpa(self, chave: str, agora: float) -> collections.deque:
        fila = self._falhas[chave]
        while fila and fila[0] < agora - self.JANELA:
            fila.popleft()
        return fila

    def espera(self, login: str, ip: str) -> int:
        """Segundos que faltam para poder tentar de novo (0 = pode tentar)."""
        agora = time.time()
        with self._trava:
            maior = 0.0
            for tipo, chave in (("login", f"login:{login}"), ("ip", f"ip:{ip}")):
                fila = self._limpa(chave, agora)
                if len(fila) >= self.LIMITES[tipo]:
                    maior = max(maior, fila[0] + self.JANELA - agora)
            return int(maior) + (1 if maior else 0)

    def falhou(self, login: str, ip: str) -> None:
        agora = time.time()
        with self._trava:
            self._falhas[f"login:{login}"].append(agora)
            self._falhas[f"ip:{ip}"].append(agora)

    def acertou(self, login: str) -> None:
        with self._trava:
            self._falhas.pop(f"login:{login}", None)


# --- limites da API pública -----------------------------------------------------------------
class ApiOcupada(Exception):
    """Todas as vagas da API pública ocupadas por mais tempo do que a espera: o pedido volta com "tente de novo"."""


class LimiteApi:
    """API pública: quantos pedidos cada chave faz por minuto e quantos pedidos da API correm ao mesmo tempo (somando
    todas as chaves, que costumam vir do mesmo servidor), para a API não tomar as conexões do banco (5) e a memória de
    quem usa o site. Fica na memória, como o limite de senhas."""

    JANELA = 60
    POR_MINUTO = 30
    SIMULTANEOS = 3
    ESPERA_VAGA = 5  # segundos esperando uma vaga antes de responder "tente de novo"

    def __init__(self, por_minuto: int = POR_MINUTO, simultaneos: int = SIMULTANEOS, espera_vaga: float = ESPERA_VAGA):
        self.por_minuto = por_minuto
        self.espera_vaga = espera_vaga
        # Contado pelo id da chave, depois de achá-la no banco: chave inventada não ocupa memória.
        self._pedidos: dict[int, collections.deque] = collections.defaultdict(collections.deque)
        self._trava = threading.Lock()
        self._vagas = threading.BoundedSemaphore(simultaneos)

    def espera(self, id_chave: int) -> int:
        """Conta um pedido da chave. Devolve os segundos que faltam para ela poder pedir de novo, se passou do limite
        (0 = pode seguir; o pedido recusado não conta)."""
        agora = time.monotonic()
        with self._trava:
            fila = self._pedidos[id_chave]
            while fila and fila[0] <= agora - self.JANELA:
                fila.popleft()
            if len(fila) >= self.por_minuto:
                return int(fila[0] + self.JANELA - agora) + 1
            fila.append(agora)
            return 0

    @contextlib.contextmanager
    def vaga(self):
        """Uma das vagas da API pelo tempo do pedido; sem vaga depois da espera, levanta ApiOcupada."""
        if not self._vagas.acquire(timeout=self.espera_vaga):
            raise ApiOcupada
        try:
            yield
        finally:
            self._vagas.release()
