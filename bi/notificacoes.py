"""Notificações do painel: o sino no topo, com o que acontece nas tarefas e nas atividades da agenda.

O sino: fica no topo do painel, só para quem tem a página Gestão (onde fica a agenda). O número é o de avisos não
lidos. Clicar no sino abre a lista com os 50 avisos mais recentes, do mais novo para o mais antigo. Clicar num aviso
marca ele como lido e abre a tarefa ou, no aviso de atividade, a agenda no dia dela. Também dá para marcar todos como
lidos. Cada pessoa vê e mexe só nos próprios avisos.

Quando o aviso nasce: de dois jeitos.
- Na hora em que outra pessoa faz algo (ninguém recebe aviso do que ele mesmo fez): a pessoa foi incluída numa tarefa
  ou numa atividade; ganhou autonomia; recebeu uma subtarefa nova ou passada para ela; o prazo da tarefa ou da
  subtarefa mudou; os dias ou o horário da atividade mudaram, ou ela foi encerrada; algo foi concluído (subtarefa e
  dia de atividade: avisa quem criou; tarefa: avisa todos dela); o atraso de uma subtarefa foi justificado (avisa
  quem criou a tarefa). O que cada ação avisa, e o que não avisa, está em bi/tarefas.py e bi/agenda.py.
- Avisos de prazo, só de tarefa e subtarefa: nada no servidor roda sozinho de tempos em tempos, então eles nascem
  quando o painel de quem recebe está aberto (ele confere ao abrir, a cada minuto e ao voltar para a aba). "Vence em
  breve": na véspera ou no dia do prazo, antes de vencer. "Venceu": para quem criou a tarefa, da subtarefa de outra
  pessoa que venceu nos últimos 7 dias. Cada um sai uma vez só por item e por prazo (prazo mudado pode avisar de
  novo). Quem não abre o painel na véspera nem no dia, antes de vencer, não recebe o "vence em breve" daquele prazo.

Quando o aviso some: em três casos.
- Excluir (a lixeira do aviso, ou Excluir todas): some do sino e do número na hora, e não dá para desfazer. O aviso
  de prazo excluído não volta.
- Passados 90 dias, o aviso é apagado, lido ou não (a limpeza roda quando o painel da pessoa confere os avisos).
- Antes disso, ele some sozinho quando a tarefa, a subtarefa ou a atividade dele é excluída (também a subtarefa que
  quem criou a tarefa tira).
Ler não faz o aviso sumir: lido, ele continua na lista, sem o destaque. A lista mostra só os 50 mais recentes: os
mais antigos saem da lista, mas, enquanto não lidos, ainda contam no número.

Notas técnicas: tabela notificacoes (migração 028), uma linha por aviso e por pessoa; excluida_em (036): excluir só
esconde, e a linha fica até a limpeza para a chave do aviso de prazo não deixar ele nascer de novo no minuto
seguinte; atividade e dia, o dia em que a agenda abre (048). Os avisos de ação são gravados por bi/tarefas.py e
bi/agenda.py com avisar, na transação da própria ação; os de prazo, por Tarefas.gerar_avisos, com a chave (única por
pessoa), que também chama limpar (DIAS_GUARDAR, 90 dias). listar traz MAX_LISTA (50). A tela é web/js/avisos.js.
"""
from __future__ import annotations

from .banco import Banco, hora

TIPOS = ("incluido", "subtarefa_nova", "prazo_mudou", "vence_em_breve", "venceu", "concluida", "justificativa")
MAX_LISTA = 50
DIAS_GUARDAR = 90


def avisar(con, para, tipo: str, texto: str, autor: int | None, tarefa: int | None, subtarefa: int | None = None,
           chave: str | None = None, *, atividade: int | None = None, dia=None) -> int:
    """Grava o aviso para cada pessoa de `para` (menos o autor), na transação de quem chama. Com a chave, o aviso que
    a pessoa já recebeu não se repete. Devolve quantos entraram. atividade e dia: o aviso de uma atividade da agenda
    (no lugar da tarefa) e o dia em que ela abre."""
    if tipo not in TIPOS:
        raise ValueError(f"tipo de aviso desconhecido: {tipo!r}")
    para = sorted(set(para) - {autor})
    entraram = 0
    for p in para:
        entraram += con.execute(
            "INSERT INTO notificacoes (usuario, tipo, tarefa, subtarefa, atividade, dia, autor, texto, chave) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (usuario, chave) DO NOTHING",
            [p, tipo, tarefa, subtarefa, atividade, dia, autor, texto, chave]).rowcount
    return entraram


class Notificacoes:
    def __init__(self, banco: Banco):
        self.banco = banco

    def contar(self, usuario: int) -> int:
        """Quantas a pessoa ainda não leu (o número no sino)."""
        with self.banco.conexao() as con:
            return _nao_lidas(con, usuario)

    def listar(self, usuario: int) -> dict:
        """As MAX_LISTA mais recentes, da mais nova para a mais antiga, e quantas não foram lidas."""
        with self.banco.conexao() as con:
            linhas = con.execute(
                "SELECT n.id, n.tipo, n.texto, n.tarefa, n.subtarefa, n.atividade, n.dia, n.autor, u.nome, n.criada_em, "
                "n.lida_em "
                "FROM notificacoes n LEFT JOIN usuarios u ON u.id = n.autor WHERE n.usuario = %s "
                "AND n.excluida_em IS NULL ORDER BY n.criada_em DESC, n.id DESC LIMIT %s",
                [usuario, MAX_LISTA]).fetchall()
            nao_lidas = _nao_lidas(con, usuario)
        return {"nao_lidas": nao_lidas,
                "itens": [{"id": i, "tipo": tipo, "texto": texto, "tarefa": tarefa, "subtarefa": sub,
                           "atividade": atividade, "dia": dia.isoformat() if dia else None,
                           "autor": {"id": autor, "nome": nome} if autor else None, "criada_em": hora(criada),
                           "lida": lida is not None}
                          for i, tipo, texto, tarefa, sub, atividade, dia, autor, nome, criada, lida in linhas]}

    def marcar_lidas(self, usuario: int, ids=None, todas: bool = False) -> int:
        """Marca como lidas as notificações ids da pessoa (as de outra pessoa ficam como estão), ou todas; devolve
        quantas ainda não foram lidas."""
        ids = None if todas else _ids(ids)
        with self.banco.conexao() as con:
            if todas:
                con.execute("UPDATE notificacoes SET lida_em = now() WHERE usuario = %s AND lida_em IS NULL", [usuario])
            elif ids:
                con.execute("UPDATE notificacoes SET lida_em = now() WHERE usuario = %s AND lida_em IS NULL "
                            "AND id = ANY(%s::bigint[])", [usuario, ids])
            return _nao_lidas(con, usuario)

    def excluir(self, usuario: int, ids=None, todas: bool = False) -> int:
        """Tira do sino as notificações ids da pessoa (as de outra pessoa ficam como estão), ou todas; devolve
        quantas ainda não foram lidas."""
        ids = None if todas else _ids(ids)
        with self.banco.conexao() as con:
            if todas:
                con.execute("UPDATE notificacoes SET excluida_em = now() WHERE usuario = %s AND excluida_em IS NULL",
                            [usuario])
            elif ids:
                con.execute("UPDATE notificacoes SET excluida_em = now() WHERE usuario = %s AND excluida_em IS NULL "
                            "AND id = ANY(%s::bigint[])", [usuario, ids])
            return _nao_lidas(con, usuario)


def _ids(ids) -> list[int]:
    try:
        return sorted({int(i) for i in ids or []})
    except (TypeError, ValueError):
        raise ValueError("notificações inválidas") from None


def _nao_lidas(con, usuario: int) -> int:
    """As que estão no sino e a pessoa ainda não leu (a excluída não conta)."""
    return con.execute("SELECT count(*) FROM notificacoes WHERE usuario = %s AND lida_em IS NULL "
                       "AND excluida_em IS NULL", [usuario]).fetchone()[0]


def limpar(con, usuario: int) -> None:
    """Apaga as notificações da pessoa com mais de DIAS_GUARDAR dias."""
    con.execute("DELETE FROM notificacoes WHERE usuario = %s AND criada_em < now() - make_interval(days => %s)",
                [usuario, DIAS_GUARDAR])
