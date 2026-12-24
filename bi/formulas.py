"""Fórmulas e regras do painel em texto, para o Assistente explicar como um número foi calculado (tabela formulas).

De onde vêm: do texto de abertura (docstring) de cada módulo de cálculo, que mora junto do código e muda no mesmo commit
que a conta. Aqui o texto só é lido (do arquivo, sem importar o módulo) e repartido:
- cada texto é dividido em blocos, os parágrafos separados por uma linha em branco. O bloco começa por um rótulo curto
  seguido de dois-pontos ("Sazonalidade: ..."), que vira o tópico; o primeiro parágrafo é o título e vira "Em uma frase".
- o bloco "Notas técnicas" (como a senha é guardada, migrações, memória) não vai para o Assistente.
- cada pessoa recebe só os textos das páginas do acesso dela; nas Premiações, só os blocos das abas dela (o rótulo diz
  a aba: "Vendedores — ...", "Supervisores — ...", "Comissão — ..." ou "Geral — ..."), e o bloco da aba Supervisores
  que cita um supervisor pelo nome (o variável e o prêmio de cada um) só vai para quem vê o quadro dele.

O Assistente lê a tabela com consultar_sql, como lê as vendas (TabelasExtras em bi/assistente.py): não há ferramenta
nova. tests/test_formulas.py confere que todo bloco tem rótulo e cabe no resultado de uma consulta.
"""
from __future__ import annotations

import ast
import re
import threading
from pathlib import Path

from .acesso import PAGINAS

PASTA = Path(__file__).resolve().parent
COLUNAS = "pagina VARCHAR, assunto VARCHAR, ordem INTEGER, topico VARCHAR, texto VARCHAR"
GERAL = "Geral"
TITULO = "Em uma frase"
NOTAS_TECNICAS = "notas técnicas"
MAX_BLOCO = 2000  # caracteres de um bloco: vários cabem num resultado de consulta (MAX_RESULTADO em bi/assistente.py)
# (módulo de bi/, páginas que liberam o texto (qualquer uma; None = todo mundo), nome da página na tabela, assunto)
TEXTOS = (
    ("configuracao", None, GERAL, "Regras gerais das vendas"),
    ("calendario", None, GERAL, "Dias úteis"),
    ("acesso", None, GERAL, "Acesso ao painel"),
    ("metas", ("metas",), PAGINAS["metas"], "Metas"),
    ("metas_clientes", ("metas", "gestao"), PAGINAS["metas"], "Listas de clientes das metas"),
    ("projecoes", ("projecoes",), PAGINAS["projecoes"], "Projeções"),
    ("sugestao", ("sugestao",), PAGINAS["sugestao"], "Sugestão de Metas"),
    ("aprovacao", ("sugestao",), PAGINAS["sugestao"], "Aprovação de metas"),
    ("ajustes", ("sugestao",), PAGINAS["sugestao"], "Ajustes de volume"),
    ("gestao", ("gestao",), PAGINAS["gestao"], "Campanhas e objetivos"),
    ("indicadores", ("gestao",), PAGINAS["gestao"], "Indicadores das campanhas"),
    ("desempenho", ("gestao",), PAGINAS["gestao"], "Painel de desempenho"),
    ("carteira", ("gestao", "sugestao", "manejo", "crm"), GERAL, "Histórico da carteira"),
    ("agenda", ("gestao",), PAGINAS["gestao"], "Agenda"),
    ("tarefas", ("gestao",), PAGINAS["gestao"], "Tarefas da agenda"),
    ("notificacoes", ("gestao",), PAGINAS["gestao"], "Avisos do sino"),
    ("google_agenda", ("gestao",), PAGINAS["gestao"], "Google Agenda"),
    ("premiacoes", ("premiacoes",), PAGINAS["premiacoes"], "Premiações"),
    ("devolucoes", ("devolucoes",), PAGINAS["devolucoes"], "Devoluções"),
    ("inadimplencia", ("inadimplencia",), PAGINAS["inadimplencia"], "Inadimplência"),
    ("credito", ("credito",), PAGINAS["credito"], "Reavaliação de Crédito"),
    ("reanalise", ("credito",), PAGINAS["credito"], "Reanálises de crédito"),
    ("capa_credito", ("credito",), PAGINAS["credito"], "Capa de análise de crédito"),
    ("gravacao", ("credito",), PAGINAS["credito"], "Gravação do limite e do prazo no ERP"),
    ("liberacao", ("credito",), PAGINAS["credito"], "Liberação temporária de limite e prazo"),
    ("serasa", ("credito",), PAGINAS["credito"], "Dados do Serasa"),
    ("manejo", ("manejo",), PAGINAS["manejo"], "Manejo da Base"),
    ("crm", ("crm",), PAGINAS["crm"], "CRM"),
    ("custo_pessoal", ("custo_pessoal",), PAGINAS["custo_pessoal"], "Custo pessoal"),
    ("sincronizacao", ("sincronizacao",), PAGINAS["sincronizacao"], "Sincronização"),
)
# Nas Premiações, a aba de cada bloco pelo começo do rótulo (as chaves de ABAS em bi/premiacoes.py; None = todas).
ABAS_PREMIACOES = {"vendedores": "vendedores", "supervisores": "supervisores", "comissão": "comissao", "geral": None}
SUPERVISORES = ("marcos", "ronaldo", "valdirene")  # os quadros da aba Supervisores (SUPERVISORES em bi/premiacoes.py)
_ROTULO = re.compile(r"^([^\n:]{2,90}):(?:\s+|$)")
_TRAVESSAO = re.compile(r"\s+[—–-]\s+")


def blocos(texto: str) -> tuple[str, list[tuple[str | None, str]]]:
    """(título, [(rótulo, texto do bloco sem o rótulo)]): os parágrafos do texto, separados por linha em branco. O
    rótulo é None no bloco que não começa por "rótulo curto:" (tests/test_formulas.py não deixa passar)."""
    partes = [p.strip() for p in re.split(r"\n[ \t]*\n", (texto or "").strip()) if p.strip()]
    if not partes:
        return "", []
    saida = []
    for p in partes[1:]:
        m = _ROTULO.match(p)
        saida.append((m.group(1).strip(), p[m.end():].strip()) if m else (None, p))
    return partes[0], saida


def texto_do_modulo(modulo: str) -> str:
    """O texto de abertura de bi/<modulo>.py, lido do arquivo (sem importar: bi/assistente.py usa este módulo)."""
    return ast.get_docstring(ast.parse((PASTA / f"{modulo}.py").read_text(encoding="utf-8")), clean=True) or ""


def aba_do_rotulo(rotulo: str) -> tuple[bool, str | None]:
    """Nas Premiações: (o rótulo diz a aba?, a aba; None = vale para todas)."""
    comeco = _TRAVESSAO.split(rotulo, maxsplit=1)[0].strip().lower()
    return comeco in ABAS_PREMIACOES, ABAS_PREMIACOES.get(comeco)


class Formulas:
    """Os textos repartidos, lidos uma vez (os arquivos só mudam com uma versão nova do painel)."""

    def __init__(self):
        self._itens: list[dict] | None = None
        self._trava = threading.Lock()

    def itens(self) -> list[dict]:
        """Todos os blocos, na ordem: {modulo, paginas, pagina, assunto, ordem, topico, texto} e, nas Premiações, aba e
        supervisores (os citados pelo nome num bloco da aba Supervisores)."""
        with self._trava:
            if self._itens is None:
                itens = []
                for modulo, paginas, pagina, assunto in TEXTOS:
                    titulo, lista = blocos(texto_do_modulo(modulo))
                    for ordem, (rotulo, texto) in enumerate([(TITULO, titulo), *lista]):
                        if not texto or (rotulo or "").strip().lower().startswith(NOTAS_TECNICAS):
                            continue
                        aba = aba_do_rotulo(rotulo or "")[1] if modulo == "premiacoes" else None
                        citados = tuple(s for s in SUPERVISORES if aba == "supervisores"
                                        and re.search(rf"\b{s}\b", f"{rotulo} {texto}", re.IGNORECASE))
                        itens.append({"modulo": modulo, "paginas": paginas, "pagina": pagina, "assunto": assunto,
                                      "ordem": ordem, "topico": rotulo or GERAL, "texto": texto, "aba": aba,
                                      "supervisores": citados})
                self._itens = itens
            return self._itens

    def linhas(self, paginas, abas_premiacoes: list[str] | None = None,
               supervisores: list[str] | None = None) -> list[tuple]:
        """As linhas da tabela formulas de uma pessoa. paginas: as do acesso dela. abas_premiacoes e supervisores: as
        abas e os quadros de supervisor das Premiações que ela vê (None = todos, o administrador)."""
        tem = set(paginas or ())
        saida = []
        for i in self.itens():
            if i["paginas"] is not None and not tem.intersection(i["paginas"]):
                continue
            if i["aba"] is not None and abas_premiacoes is not None and i["aba"] not in abas_premiacoes:
                continue
            if supervisores is not None and not set(i["supervisores"]) <= set(supervisores):
                continue
            saida.append((i["pagina"], i["assunto"], i["ordem"], i["topico"], i["texto"]))
        return saida
