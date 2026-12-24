"""As gravações do BI no banco do ERP: o limite de crédito e o prazo de um cliente, e o setor de um funcionário.

Para que serve: quem analisa o crédito registra no site o limite e o prazo liberados e, se tiver a permissão, manda
gravar no ERP pelo botão da página (bi/gravacao.py). O site guarda o pedido e o entrega ao coletor como uma ordem
assinada (bi/ordem_gravacao.py). O coletor atende aqui. O resto do coletor continua só lendo, pela conexão somente
leitura de bi/fb.py.

O que muda no ERP: uma linha de CLIENTES, três colunas. LIMITECREDITO (o limite, em R$), ID_OPCAOPAGAMENTO (o número
do prazo em OPCAOPAGAMENTO) e DATAULTIMAATUALIZACAO (a hora, como o programa do ERP faz ao salvar o cadastro; o Força
de Vendas lê essa data). O próprio banco carimba ULTIMAATUALIZACAO por um gatilho dele. Nada mais é tocado: nenhuma
outra coluna, nenhuma outra tabela, nenhuma linha criada ou apagada.

O setor de um funcionário (página Custo Pessoal, bi/gravacao_setor.py): uma linha de FUNCIONARIOS, uma coluna,
ID_SETOR (o número do setor em SETORES). O gatilho do ERP carimba ULTIMAATUALIZACAO, como em CLIENTES. Nada mais é
tocado. Antes de gravar, na mesma transação: o funcionário existe, tem o CPF da ordem e está ativo (um CPF pode ter um
cadastro antigo, inativo, de quando a pessoa era de outra empresa: esse nunca é mudado); o setor ainda é o que a pessoa
viu; o setor novo existe em SETORES, com o nome que ela escolheu, e não é um dos marcados "NAO USAR" (o banco do ERP
aceita qualquer número em ID_SETOR, então quem confere é o coletor); se já está no setor novo, nada é gravado. Depois de
gravar, relê e só confirma se ficou como pedido e a gravação alcançou exatamente uma linha.

As instruções: são seis textos fixos neste arquivo (LER_CLIENTE, LER_PRAZO e GRAVAR, do crédito; LER_FUNCIONARIO,
LER_SETOR e GRAVAR_SETOR, do setor). Os valores entram só como parâmetros, nunca dentro do texto. Nada do que vem do
site vira SQL. tests/test_fb_gravacao.py confere que este é o único arquivo do coletor que grava e que GRAVAR e
GRAVAR_SETOR são as únicas instruções que não são SELECT.

O que é conferido antes de gravar, na mesma transação:
- o cliente existe no cadastro;
- o cadastro ainda está com o limite e o prazo que a pessoa viu ao pedir (se alguém mudou no ERP nesse meio tempo, a
  ordem é recusada e a resposta diz como o cadastro está);
- o prazo novo existe, está ativo e tem o nome que a pessoa escolheu (o banco do ERP aceita qualquer número ali, então
  quem confere é o coletor);
- se o cadastro já está com o limite e o prazo novos, nada é gravado e a resposta diz que já estava.
Depois de gravar, o coletor relê a linha e só confirma se ela ficou com os valores pedidos e a gravação alcançou
exatamente uma linha. Qualquer coisa diferente disso desfaz tudo.

Registro em uso: o ERP regrava a linha do cliente a cada título criado ou recebido (um gatilho dele). Se outra
transação está com a linha naquele instante, a gravação daqui não espera: desiste na hora, sem gravar (Ocupado), e o
coletor tenta de novo no sinal seguinte. A transação daqui dura alguns milésimos de segundo.

Notas técnicas: transação de escrita, snapshot, sem esperar por trava (isc_tpb_write, isc_tpb_concurrency,
isc_tpb_nowait), uma por ordem. A transação padrão da conexão fica somente leitura: só o que passa por
limite_e_prazo() e setor() gravam. Ensaiado numa cópia do banco: o limite e o prazo em 21/12/2026
(logs/ensaio_gravacao_limite_prazo.py), o setor em 24/12/2026 (logs/ensaio_gravacao_setor.py: a trava entre duas
conexões num banco novo, porque a cópia do ERP disponível, tirada com o banco em uso, não aceita gravação concorrente).
"""
from __future__ import annotations

import datetime as dt
import logging

import fdb
from fdb import ibase

from . import fb
from .ordem_gravacao import TIPO_SETOR, nome_prazo

log = logging.getLogger("bi.fb_gravacao")

LER_CLIENTE = ("SELECT c.LIMITECREDITO, c.ID_OPCAOPAGAMENTO, o.NOME FROM CLIENTES c "
               "LEFT JOIN OPCAOPAGAMENTO o ON o.ID_OPCAO = c.ID_OPCAOPAGAMENTO WHERE c.ID_CLIENTE = ?")
LER_PRAZO = "SELECT NOME, INATIVO FROM OPCAOPAGAMENTO WHERE ID_OPCAO = ?"
GRAVAR = ("UPDATE CLIENTES SET LIMITECREDITO = ?, ID_OPCAOPAGAMENTO = ?, DATAULTIMAATUALIZACAO = CURRENT_TIMESTAMP "
          "WHERE ID_CLIENTE = ?")
LER_FUNCIONARIO = "SELECT ID_SETOR, CPF, INATIVO FROM FUNCIONARIOS WHERE ID_FUNCIONARIO = ?"
LER_SETOR = "SELECT NOME FROM SETORES WHERE ID_SETOR = ?"
GRAVAR_SETOR = "UPDATE FUNCIONARIOS SET ID_SETOR = ? WHERE ID_FUNCIONARIO = ?"
TOLERANCIA = 0.005  # R$: o limite é guardado com casas além dos centavos
# Os códigos do Firebird para "outra transação está com o registro": lock conflict, deadlock e update conflict.
CONFLITOS = (335544345, 335544336, 335544451)
TEXTOS_DE_CONFLITO = ("lock conflict", "deadlock", "update conflicts with concurrent update")
OCUPADO = "o cadastro do cliente estava em uso no ERP naquele instante"
OCUPADO_FUNCIONARIO = "o cadastro do funcionário estava em uso no ERP naquele instante"


def setor_que_nao_se_usa(nome) -> bool:
    """Os setores que o ERP marca no nome para não usar ("NAO USAR SETOR PADRAO", "NÃO USAR TRANSPORTE")."""
    return nome_prazo(nome).upper().replace("Ã", "A").startswith("NAO USAR")


def _texto_erp(valor, codificacao: str) -> str | None:
    return valor.decode(codificacao, errors="replace") if isinstance(valor, bytes) else valor


def _digitos(valor, codificacao: str) -> str:
    return "".join(c for c in str(_texto_erp(valor, codificacao) or "") if c.isdigit())


class Ocupado(Exception):
    """Outra transação do ERP está com a linha do cliente agora: nada foi gravado, e vale tentar de novo."""


def tpb_gravacao():
    """A transação da gravação: escrita, snapshot e sem esperar por trava."""
    tpb = fdb.TPB()
    tpb.access_mode = ibase.isc_tpb_write
    tpb.isolation_level = ibase.isc_tpb_concurrency
    tpb.lock_resolution = ibase.isc_tpb_nowait
    return tpb


def _conflito(erro: Exception) -> bool:
    codigo = erro.args[2] if len(getattr(erro, "args", ())) > 2 else None
    return codigo in CONFLITOS or any(t in str(erro) for t in TEXTOS_DE_CONFLITO)


def _linha_do_cliente(linhas: list, codificacao: str) -> tuple[float, int, str | None] | None:
    """(limite, número do prazo, nome do prazo) da linha lida, ou None se o cliente não existe. Limite vazio conta
    como 0 e prazo vazio como 0 (sem prazo), como na leitura do painel."""
    if len(linhas) != 1:
        return None
    limite, prazo, nome = linhas[0]
    if isinstance(nome, bytes):
        nome = nome.decode(codificacao, errors="replace")
    return float(limite or 0), int(prazo or 0), nome_prazo(nome) or None


class GravacaoNoERP:
    """Uso: `with GravacaoNoERP(...) as erp: resultado = erp.limite_e_prazo(ordem)`."""

    def __init__(self, arquivo: str, usuario: str, senha: str, host: str = "localhost",
                 fbclient: str | None = None, codificacao: str = "cp1252"):
        fb.carregar_api(fbclient)
        self.codificacao = codificacao
        dsn = f"{host}:{arquivo}" if host else arquivo
        self.con = fdb.connect(dsn=dsn, user=usuario, password=senha, charset="NONE", sql_dialect=3)
        self.con._python_charset = fb._codec_tolerante(codificacao)
        # Fora de limite_e_prazo(), esta conexão também não grava: a transação que o fdb abriria sozinho é de leitura.
        leitura = fb.tpb_somente_leitura()
        self.con.default_tpb = leitura
        self.con.main_transaction.default_tpb = leitura

    def limite_e_prazo(self, ordem: dict) -> dict:
        """Atende uma ordem já conferida (bi/ordem_gravacao.py conferir). Devolve o resultado: gravado, ja_estava ou
        recusado (com o código do motivo: sem_cliente, mudou ou prazo), sempre com o que foi lido no cadastro antes.
        Ocupado: a linha está em uso no ERP, nada foi gravado. Outro erro: nada foi gravado."""
        cliente, limite, prazo = ordem["cliente"], ordem["limite"], ordem["prazo"]
        tr = self.con.trans(default_tpb=tpb_gravacao())
        confirmada = False
        try:
            cur = tr.cursor()
            cur.execute(LER_CLIENTE, (cliente,))
            antes = _linha_do_cliente(cur.fetchall(), self.codificacao)
            if antes is None:
                return {"resultado": "recusado", "codigo": "sem_cliente",
                        "motivo": "o cliente não existe no cadastro do ERP"}
            lido = {"limite_lido": antes[0], "prazo_lido": antes[1], "prazo_lido_nome": antes[2]}
            if abs(antes[0] - limite) < TOLERANCIA and antes[1] == prazo:
                return {"resultado": "ja_estava", **lido}
            if abs(antes[0] - ordem["limite_antes"]) >= TOLERANCIA or antes[1] != ordem["prazo_antes"]:
                return {"resultado": "recusado", "codigo": "mudou", **lido,
                        "motivo": "o cadastro do ERP não está mais como estava quando o pedido foi feito"}
            cur.execute(LER_PRAZO, (prazo,))
            opcao = cur.fetchall()
            nome = opcao[0][0].decode(self.codificacao, "replace") if opcao and isinstance(opcao[0][0], bytes) else (
                opcao[0][0] if opcao else None)
            if len(opcao) != 1 or int(opcao[0][1] or 0) == 1 or nome_prazo(nome) != ordem["prazo_nome"]:
                return {"resultado": "recusado", "codigo": "prazo", **lido,
                        "motivo": f"o prazo {ordem['prazo_nome']} não existe mais no ERP, está inativo ou mudou de nome"}
            cur.execute(GRAVAR, (limite, prazo, cliente))
            if cur.rowcount != 1:
                raise RuntimeError(f"a gravação alcançou {cur.rowcount} linhas em vez de 1; desfeita")
            cur.execute(LER_CLIENTE, (cliente,))
            depois = _linha_do_cliente(cur.fetchall(), self.codificacao)
            if depois is None or abs(depois[0] - limite) >= TOLERANCIA or depois[1] != prazo:
                raise RuntimeError("a releitura depois de gravar não trouxe os valores pedidos; desfeita")
            tr.commit()
            confirmada = True
            return {"resultado": "gravado", **lido}
        except fdb.DatabaseError as e:
            if _conflito(e):
                raise Ocupado(OCUPADO) from None
            raise
        finally:
            if not confirmada:
                try:
                    tr.rollback()
                except Exception:
                    pass

    def setor(self, ordem: dict) -> dict:
        """Atende uma ordem de setor já conferida. Devolve o resultado: gravado, ja_estava ou recusado (com o código do
        motivo: sem_funcionario, outro_cpf, inativo, mudou ou setor), sempre com o setor que estava no cadastro antes
        (setor_lido e setor_lido_nome). Ocupado: a linha está em uso no ERP, nada foi gravado. Outro erro: nada foi
        gravado."""
        funcionario, setor = ordem["funcionario"], ordem["setor"]
        tr = self.con.trans(default_tpb=tpb_gravacao())
        confirmada = False
        try:
            cur = tr.cursor()
            cur.execute(LER_FUNCIONARIO, (funcionario,))
            linhas = cur.fetchall()
            if len(linhas) != 1:
                return {"resultado": "recusado", "codigo": "sem_funcionario",
                        "motivo": "o funcionário não existe no cadastro do ERP"}
            id_setor, cpf, inativo = linhas[0]
            id_setor = int(id_setor or 0)
            cur.execute(LER_SETOR, (id_setor,))
            atual = cur.fetchall()
            lido = {"setor_lido": id_setor,
                    "setor_lido_nome": nome_prazo(_texto_erp(atual[0][0], self.codificacao)) or None if atual else None}
            if _digitos(cpf, self.codificacao) != ordem["cpf"]:
                return {"resultado": "recusado", "codigo": "outro_cpf", **lido,
                        "motivo": "o cadastro do ERP com esse número é de outra pessoa (o CPF não confere)"}
            if int(inativo or 0) == 1:
                return {"resultado": "recusado", "codigo": "inativo", **lido,
                        "motivo": "o cadastro do funcionário está inativo no ERP"}
            if id_setor == setor:
                return {"resultado": "ja_estava", **lido}
            if id_setor != ordem["setor_antes"]:
                return {"resultado": "recusado", "codigo": "mudou", **lido,
                        "motivo": "o setor no ERP não está mais como estava quando o pedido foi feito"}
            cur.execute(LER_SETOR, (setor,))
            novo = cur.fetchall()
            nome = nome_prazo(_texto_erp(novo[0][0], self.codificacao)) if len(novo) == 1 else None
            if nome is None or nome != ordem["setor_nome"] or setor_que_nao_se_usa(nome):
                return {"resultado": "recusado", "codigo": "setor", **lido,
                        "motivo": f"o setor {ordem['setor_nome']} não existe mais no ERP, mudou de nome ou é para não usar"}
            cur.execute(GRAVAR_SETOR, (setor, funcionario))
            if cur.rowcount != 1:
                raise RuntimeError(f"a gravação alcançou {cur.rowcount} linhas em vez de 1; desfeita")
            cur.execute(LER_FUNCIONARIO, (funcionario,))
            depois = cur.fetchall()
            if len(depois) != 1 or int(depois[0][0] or 0) != setor:
                raise RuntimeError("a releitura depois de gravar não trouxe o setor pedido; desfeita")
            tr.commit()
            confirmada = True
            return {"resultado": "gravado", **lido}
        except fdb.DatabaseError as e:
            if _conflito(e):
                raise Ocupado(OCUPADO_FUNCIONARIO) from None
            raise
        finally:
            if not confirmada:
                try:
                    tr.rollback()
                except Exception:
                    pass

    def fechar(self) -> None:
        try:
            self.con.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fechar()


def _curto(erro, tamanho: int = 200) -> str:
    return " ".join(str(erro).replace("\\n", " ").split())[:tamanho]


def executar(banco, ordens: list[dict]) -> list[dict]:
    """Atende as ordens já conferidas, uma transação para cada, e devolve um resultado por ordem: {id, em, resultado,
    ...}. resultado: gravado, ja_estava, recusado (não vai ser tentada de novo), ocupado (o registro estava em uso ou o
    banco não respondeu: vale tentar de novo) ou falhou (erro inesperado; nada gravado). banco: a seção [banco] do
    config.ini do coletor. Nunca levanta."""
    agora = lambda: dt.datetime.now().isoformat(timespec="seconds")  # noqa: E731
    try:
        erp = GravacaoNoERP(banco["arquivo"], banco["usuario"], banco["senha"], banco.get("host", ""),
                            banco.get("fbclient") or None, banco.get("codificacao", "cp1252"))
    except Exception as e:
        log.warning("gravação no ERP: não conectou ao banco (%s); as ordens ficam para a próxima tentativa", _curto(e))
        return [{"id": o["id"], "em": agora(), "resultado": "ocupado",
                 "motivo": "o coletor não conseguiu conectar ao banco do ERP"} for o in ordens]
    resultados = []
    with erp:
        for o in ordens:
            try:
                r = erp.setor(o) if o["tipo"] == TIPO_SETOR else erp.limite_e_prazo(o)
            except Ocupado as e:
                r = {"resultado": "ocupado", "motivo": str(e)}
            except Exception as e:
                log.exception("gravação no ERP: a ordem %s falhou e foi desfeita", o["id"])
                r = {"resultado": "falhou", "motivo": f"erro ao gravar no ERP, nada foi gravado: {_curto(e)}"}
            r = {"id": o["id"], "em": agora(), **r}
            motivo = f" - {r['motivo']}" if r.get("motivo") else ""
            if o["tipo"] == TIPO_SETOR:
                log.info("ordem %s, funcionário %s: %s (no cadastro: setor %s %s; pedido: setor %s %s)%s", o["id"],
                         o["funcionario"], r["resultado"], r.get("setor_lido"), r.get("setor_lido_nome"), o["setor"],
                         o["setor_nome"], motivo)
            else:
                log.info("ordem %s, cliente %s: %s (no cadastro: limite %s, prazo %s; pedido: limite %.2f, prazo %s %s)%s",
                         o["id"], o["cliente"], r["resultado"], r.get("limite_lido"), r.get("prazo_lido"), o["limite"],
                         o["prazo"], o["prazo_nome"], motivo)
            resultados.append(r)
    return resultados
