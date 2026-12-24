"""A ordem de gravação no ERP: o que o site entrega ao coletor para ele mudar uma coisa no cadastro do ERP.

Há dois tipos de ordem, cada um com os seus campos fixos:
- limite_prazo (página Reavaliação de Crédito, bi/gravacao.py): o número dela, o cliente, o limite e o prazo que a
  pessoa viu no cadastro (antes), o limite e o prazo novos e a hora do pedido;
- setor_funcionario (página Custo Pessoal, bi/gravacao_setor.py): o número dela, o funcionário (ID_FUNCIONARIO), os
  11 dígitos do CPF dele, o setor que a pessoa viu (antes), o setor novo (o número e o nome em SETORES) e a hora.

O site nunca manda comando nem SQL ao coletor. O que o coletor faz com cada tipo está escrito no código dele
(bi/fb_gravacao.py): uma instrução por tipo, sempre a mesma. Os números das ordens dos dois tipos vêm da mesma
sequência no site (a de credito_gravacoes): nunca há duas ordens com o mesmo número.

A ordem vai assinada com a chave do envio dos dados ([publicacao] chave, a mesma nos dois lados; HMAC-SHA256 de todos os
campos). O coletor confere a assinatura e o formato de cada campo antes de abrir o banco, e de novo no processo que
grava. Ordem com mais de 15 minutos não vale. Quem não tem a chave não consegue montar uma ordem, mesmo que se passe
pelo site.

Este arquivo não conecta em nada e não carrega o Firebird: o site e o coletor usam o mesmo.
"""
from __future__ import annotations

import hashlib
import hmac
import math
import time

VERSAO = 1
TIPO = "limite_prazo"
TIPO_SETOR = "setor_funcionario"
TIPOS = (TIPO, TIPO_SETOR)  # os que este código conhece (o coletor conta ao site no sinal)
VALIDADE = 15 * 60  # segundos: a mesma folga de relógio do envio dos dados (bi/publicacao.py)
MAX_NOME = 100
MAX_POR_VEZ = 20  # ordens numa resposta do site


class OrdemInvalida(ValueError):
    """A ordem não tem o formato esperado, a assinatura não confere ou ela passou da validade."""


def nome_prazo(nome) -> str:
    """O nome de um prazo do ERP sem espaços nas pontas nem repetidos no meio, para comparar."""
    return " ".join(str(nome or "").split())


def _inteiro(valor, nome: str, minimo: int) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < minimo:
        raise OrdemInvalida(f"{nome} da ordem não é um número inteiro válido")
    return valor


def _reais(valor, nome: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor) or valor < 0:
        raise OrdemInvalida(f"{nome} da ordem não é um valor em reais")
    return round(float(valor), 2)


def _cpf(valor) -> str:
    if not isinstance(valor, str) or len(valor) != 11 or not valor.isdigit():
        raise OrdemInvalida("o CPF da ordem não tem os 11 dígitos")
    return valor


def _limpa(ordem) -> dict:
    """Só os campos conhecidos, cada um no tipo certo. OrdemInvalida para o resto."""
    if not isinstance(ordem, dict):
        raise OrdemInvalida("ordem em formato desconhecido")
    if ordem.get("v") != VERSAO or ordem.get("tipo") not in TIPOS:
        raise OrdemInvalida("ordem de um tipo que este coletor não conhece")
    if ordem["tipo"] == TIPO_SETOR:
        nome = ordem.get("setor_nome")
        if not isinstance(nome, str) or not nome_prazo(nome) or len(nome) > MAX_NOME:
            raise OrdemInvalida("o nome do setor da ordem não é um texto válido")
        return {"v": VERSAO, "tipo": TIPO_SETOR, "id": _inteiro(ordem.get("id"), "o número", 1),
                "funcionario": _inteiro(ordem.get("funcionario"), "o funcionário", 1), "cpf": _cpf(ordem.get("cpf")),
                "setor_antes": _inteiro(ordem.get("setor_antes"), "o setor de antes", 0),  # 0 = estava sem setor
                "setor": _inteiro(ordem.get("setor"), "o setor novo", 1), "setor_nome": nome_prazo(nome),
                "pedida_em": _inteiro(ordem.get("pedida_em"), "a hora", 1)}
    nome = ordem.get("prazo_nome")
    if not isinstance(nome, str) or not nome_prazo(nome) or len(nome) > MAX_NOME:
        raise OrdemInvalida("o nome do prazo da ordem não é um texto válido")
    return {"v": VERSAO, "tipo": TIPO, "id": _inteiro(ordem.get("id"), "o número", 1),
            "cliente": _inteiro(ordem.get("cliente"), "o cliente", 1),
            "limite_antes": _reais(ordem.get("limite_antes"), "o limite de antes"),
            "prazo_antes": _inteiro(ordem.get("prazo_antes"), "o prazo de antes", 0),  # 0 = o cliente estava sem prazo
            "limite": _reais(ordem.get("limite"), "o limite novo"),
            "prazo": _inteiro(ordem.get("prazo"), "o prazo novo", 1),
            "prazo_nome": nome_prazo(nome),
            "pedida_em": _inteiro(ordem.get("pedida_em"), "a hora", 1)}


def _texto(o: dict) -> str:
    if o["tipo"] == TIPO_SETOR:
        return "\n".join(["gravacao-erp", str(o["v"]), o["tipo"], str(o["id"]), str(o["funcionario"]), o["cpf"],
                          str(o["setor_antes"]), str(o["setor"]), o["setor_nome"], str(o["pedida_em"])])
    return "\n".join(["gravacao-erp", str(o["v"]), o["tipo"], str(o["id"]), str(o["cliente"]),
                      f"{o['limite_antes']:.2f}", str(o["prazo_antes"]), f"{o['limite']:.2f}", str(o["prazo"]),
                      o["prazo_nome"], str(o["pedida_em"])])


def _assinatura(chave: str, o: dict) -> str:
    return hmac.new(chave.encode(), _texto(o).encode("utf-8"), hashlib.sha256).hexdigest()


def montar(chave: str, id_: int, cliente: int, limite_antes: float, prazo_antes: int | None, limite: float,
           prazo: int, prazo_nome: str, pedida_em: float | None = None) -> dict:
    """No site: a ordem pronta para ir na resposta do sinal, já assinada."""
    if not chave:
        raise OrdemInvalida("o site está sem a chave em [publicacao] no config.ini")
    o = _limpa({"v": VERSAO, "tipo": TIPO, "id": id_, "cliente": cliente, "limite_antes": limite_antes,
                "prazo_antes": int(prazo_antes or 0), "limite": limite, "prazo": prazo, "prazo_nome": prazo_nome,
                "pedida_em": int(time.time() if pedida_em is None else pedida_em)})
    return {**o, "assinatura": _assinatura(chave, o)}


def montar_setor(chave: str, id_: int, funcionario: int, cpf: str, setor_antes: int | None, setor: int,
                 setor_nome: str, pedida_em: float | None = None) -> dict:
    """No site: a ordem de troca do setor de um funcionário, pronta para ir na resposta do sinal, já assinada."""
    if not chave:
        raise OrdemInvalida("o site está sem a chave em [publicacao] no config.ini")
    o = _limpa({"v": VERSAO, "tipo": TIPO_SETOR, "id": id_, "funcionario": funcionario, "cpf": cpf,
                "setor_antes": int(setor_antes or 0), "setor": setor, "setor_nome": setor_nome,
                "pedida_em": int(time.time() if pedida_em is None else pedida_em)})
    return {**o, "assinatura": _assinatura(chave, o)}


def conferir(chave: str, ordem, agora: float | None = None) -> dict:
    """No coletor: a ordem conferida (formato, assinatura e validade), sem a assinatura. OrdemInvalida se não vale."""
    o = _limpa(ordem)
    if not chave:
        raise OrdemInvalida("o coletor está sem a chave em [publicacao] no config.ini")
    assinatura = ordem.get("assinatura")
    if not isinstance(assinatura, str) or not hmac.compare_digest(_assinatura(chave, o), assinatura):
        raise OrdemInvalida("a assinatura da ordem não confere (a chave em [publicacao] é a mesma do site?)")
    if abs((time.time() if agora is None else agora) - o["pedida_em"]) > VALIDADE:
        raise OrdemInvalida("a ordem passou da validade (ou o relógio desta máquina está muito diferente do site)")
    return o
