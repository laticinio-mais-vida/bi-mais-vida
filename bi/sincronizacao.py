"""Sincronização: quando os dados do ERP chegaram ao site, o que o coletor está fazendo e o pedido de leitura na hora.

Para que serve: a página Sincronização mostra se o site está em dia com o ERP e deixa o administrador pedir uma leitura
agora, sem esperar o próximo horário da agenda. Uma sincronização é o coletor ler o ERP e mandar os dados ao site.

De onde vêm as informações: de dois lugares.
- Do sinal do coletor. O coletor (bi/coletor.py) só faz conexões de saída: o site não consegue chamá-lo. Por isso ele
  manda um sinal ao site a cada 20 segundos (a cada 10 durante uma leitura), assinado com a mesma chave do envio dos
  dados. O sinal diz a agenda, a próxima leitura, a leitura em andamento (quando começou, em que consulta está e quanto
  costuma levar) e as últimas leituras (quanto duraram, se deram certo). A resposta do site diz se há pedido esperando.
- Do recebimento dos dados. Quando um pacote chega e o site troca os dados, a sincronização fica "feita", com a hora da
  chegada e o tamanho do pacote.

O pedido "Sincronizar agora": só o administrador pede. O site grava o pedido e o entrega na resposta do sinal seguinte;
o coletor então lê o ERP e manda os dados, como numa leitura da agenda. Do clique aos dados novos são 6 a 8 minutos.
O site só pode pedir "leia agora": não manda comando nem consulta, e o coletor continua fazendo as mesmas leituras.

Quando o pedido não é aceito: em três casos, e a página diz qual.
- O coletor está sem dar sinal há mais de 2 minutos (parado pelo TI, servidor ou internet fora).
- Já há uma sincronização em andamento (uma de cada vez).
- A última leitura terminou há menos de 15 minutos: cada leitura ocupa o servidor do ERP por uns 6 minutos. O número
  é o de [coletor] intervalo_pedido_min no config.ini do coletor, que confere a mesma regra do lado dele.

O que acontece com o pedido: se o coletor não o pega em 5 minutos, ele expira. Se uma leitura da agenda começa na mesma
hora, ela atende o pedido. Se o coletor recusa (a regra dos 15 minutos, conferida por ele), a página mostra o motivo.

As ordens de gravação: a resposta do sinal também leva as ordens de gravação do limite e do prazo de um cliente no
ERP, pedidas na página de crédito por quem tem a permissão (bi/gravacao.py), e o sinal seguinte traz o resultado de
cada uma. A página Sincronização não mostra isso: aparece na página do cliente.

A situação que a página mostra: uma destas.
- Sincronizando: há um pedido esperando ou uma leitura em andamento.
- Coletor sem sinal: o último sinal tem mais de 2 minutos.
- Falha: a última leitura ou o último envio falhou, e o coletor vai tentar de novo (a página diz quando).
- Atrasado: passou um horário da agenda há mais de 20 minutos e os dados do site são de antes dele. Não conta como
  atraso o horário que o coletor deu como atendido por uma leitura terminada pouco antes (os mesmos 15 minutos).
- Em dia: nenhuma das anteriores.

A barra de andamento: a página calcula pelo relógio. O pedido esperando o coletor ocupa o começo; a leitura avança pelo
tempo já gasto sobre o tempo da última leitura (o coletor informa); o envio ao site ocupa o fim. O texto ao lado diz a
etapa e em que consulta a leitura está.

No computador da empresa: a página só explica que ali os dados vêm da cópia do banco; não há sinal nem pedido.

Notas técnicas: tabela sincronizacoes (migração 053), uma linha por sincronização; as linhas com mais de 90 dias são
apagadas. O último sinal fica só na memória (depois de reiniciar o site, volta em até 20 segundos). A rota do sinal é
ROTA_SINAL, sem login, com a assinatura conferida por bi/publicacao.py conferir_assinatura. A tela é
web/js/sincronizacao.js.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading

from .acesso import eh_admin
from .banco import Banco, BancoForaDoAr, hora
from .gravacao import validar_do_sinal

log = logging.getLogger("bi.sincronizacao")

ROTA_SINAL = "/api/coletor/sinal"
MAX_SINAL = 64 * 1024   # bytes do corpo de um sinal
SEM_SINAL = 120         # segundos sem sinal para o coletor contar como parado
EXPIRA_PEDIDO = 5 * 60  # segundos para o coletor pegar o pedido
ATRASO = 20 * 60        # segundos depois de um horário da agenda sem dados novos: "atrasado"
INTERVALO_PADRAO = 15   # minutos entre o fim de uma leitura e um pedido novo (vale o que o coletor informar)
ESPERADO_PADRAO = 360   # segundos de uma leitura, até o coletor informar quanto levou a última
MAX_HISTORICO = 30
DIAS_GUARDAR = 90
COLUNAS = ("id, origem, situacao, pedido_em, pedido_por_nome, inicio, fim, extraido_em, data_ref, duracao, tamanho, "
           "recebido_em, erro")
INTERROMPIDA = "a leitura foi interrompida: o coletor parou ou foi reiniciado no meio dela"
EXPIROU = "o coletor não pegou o pedido em 5 minutos"


def _momento(texto) -> dt.datetime | None:
    """A data e a hora que o coletor escreveu (sem fuso, no horário de Brasília, o mesmo daqui), com o fuso."""
    if not isinstance(texto, str):
        return None
    try:
        return dt.datetime.fromisoformat(texto[:32]).astimezone()
    except ValueError:
        return None


def _texto(valor, tamanho: int = 300) -> str | None:
    if valor is None:
        return None
    return " ".join(str(valor).split())[:tamanho] or None


def _numero(valor, minimo: float, maximo: float) -> float | None:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor != valor:
        return None
    return float(valor) if minimo <= valor <= maximo else None


def _inteiro(valor, minimo: int, maximo: int) -> int | None:
    n = _numero(valor, minimo, maximo)
    return None if n is None else int(n)


def validar_sinal(corpo) -> dict:
    """Só o que o site usa do sinal, com cada valor conferido. O resto é ignorado: o sinal vem assinado, mas nada
    dele vira comando nem SQL."""
    if not isinstance(corpo, dict):
        raise ValueError("sinal em formato desconhecido")
    a, andamento = corpo.get("andamento"), None
    if isinstance(a, dict) and _momento(a.get("inicio")):
        andamento = {"inicio": _momento(a["inicio"]),
                     "origem": a.get("origem") if a.get("origem") in ("agenda", "pedido", "manual") else "agenda",
                     "pedido": _inteiro(a.get("pedido"), 1, 2 ** 53),
                     "fase": "enviando" if a.get("fase") == "enviando" else "lendo",
                     "consultas": _inteiro(a.get("consultas"), 0, 10_000),
                     "total": _inteiro(a.get("total"), 1, 10_000),
                     "esperado": _numero(a.get("esperado"), 1, 86_400)}
    ultimas = []
    for u in (corpo.get("ultimas") if isinstance(corpo.get("ultimas"), list) else [])[:10]:
        # "sem_envio" (uma leitura de teste, que não manda nada ao site) não entra no histórico
        if not isinstance(u, dict) or not _momento(u.get("inicio")) or u.get("resultado") not in (
                "feito", "falhou", "envio_pendente"):
            continue
        data_ref = None
        try:
            data_ref = dt.date.fromisoformat(str(u.get("data_ref"))[:10])
        except ValueError:
            pass
        ultimas.append({"inicio": _momento(u["inicio"]), "fim": _momento(u.get("fim")),
                        "origem": u.get("origem") if u.get("origem") in ("agenda", "pedido", "manual") else "agenda",
                        "pedido": _inteiro(u.get("pedido"), 1, 2 ** 53), "resultado": u["resultado"],
                        "erro": _texto(u.get("erro")), "extraido_em": _texto(u.get("extraido_em"), 40),
                        "duracao": _numero(u.get("duracao"), 0, 86_400), "data_ref": data_ref,
                        "enviado_em": _momento(u.get("enviado_em")),
                        "tamanho": _inteiro(u.get("tamanho"), 0, 2 ** 40)})
    r, recusado = corpo.get("recusado"), None
    if isinstance(r, dict) and _inteiro(r.get("pedido"), 1, 2 ** 53):
        recusado = {"pedido": _inteiro(r["pedido"], 1, 2 ** 53), "motivo": _texto(r.get("motivo")) or "o coletor recusou"}
    e = corpo.get("espera") if isinstance(corpo.get("espera"), dict) else {}
    intervalo = _inteiro(corpo.get("intervalo_pedido_min"), 0, 1440)
    return {"agenda": _texto(corpo.get("agenda"), 200), "proxima": _momento(corpo.get("proxima")),
            "marco": _momento(corpo.get("marco")),
            "intervalo_pedido_min": INTERVALO_PADRAO if intervalo is None else intervalo,
            "tempo_maximo_min": _inteiro(corpo.get("tempo_maximo_min"), 1, 1440),
            "andamento": andamento, "ultimas": ultimas, "recusado": recusado,
            "erro": _texto(e.get("erro")), "nova_tentativa": _momento(e.get("proxima")),
            "gravacao": validar_do_sinal(corpo.get("gravacao"))}


def _linha(r) -> dict:
    return {"id": r[0], "origem": r[1], "situacao": r[2], "pedido_em": hora(r[3]), "pedido_por": r[4],
            "inicio": hora(r[5]), "fim": hora(r[6]), "extraido_em": r[7], "data_ref": r[8].isoformat() if r[8] else None,
            "duracao": r[9], "tamanho": r[10], "recebido_em": hora(r[11]), "erro": r[12]}


class Sincronizacao:
    """vps: só o site tem sinal, pedido e histórico. agora: o relógio (os testes trocam)."""

    def __init__(self, banco: Banco, cache, vps: bool, agora=None):
        self.banco, self.cache, self.vps = banco, cache, vps
        self._agora = agora or (lambda: dt.datetime.now().astimezone())
        self._trava = threading.Lock()
        self._sinal: dict | None = None  # o último sinal do coletor, já conferido
        self._sinal_em: dt.datetime | None = None
        self._vistas: dict = {}  # as últimas leituras do sinal que já estão no banco como vieram
        self.gravacoes = None  # a gravação do limite e do prazo no ERP (bi/gravacao.py), ligada depois de criar os dois
        self.trocas_setor = None  # a troca de setor do Custo Pessoal no ERP (bi/gravacao_setor.py), idem

    # --- o sinal do coletor ------------------------------------------------------------------------------------------
    def sinal(self, corpo) -> dict:
        """Guarda o sinal, acerta o histórico com o que ele conta e devolve o pedido que estiver esperando, mais as
        ordens de gravação no ERP que estiverem esperando. Com o banco fora do ar o sinal vale assim mesmo (a página
        mostra o coletor ligado); o pedido e as ordens esperam o banco voltar."""
        s = validar_sinal(corpo)
        with self._trava:
            self._sinal, self._sinal_em = s, self._agora()
            pedido, ordens = None, []
            try:
                with self.banco.conexao() as con:
                    self._expirar(con)
                    self._conciliar(con, s)
                    if not s["andamento"]:  # ocupado, o coletor não começa outra: o pedido espera (ou a leitura o atende)
                        r = con.execute("SELECT id FROM sincronizacoes WHERE situacao = 'aguardando' ORDER BY id "
                                        "LIMIT 1").fetchone()
                        pedido = r[0] if r else None
                    if self.gravacoes is not None:  # não espera a leitura terminar: é outra conexão, e leva milésimos
                        ordens = self.gravacoes.do_sinal(con, s["gravacao"])
                    if self.trocas_setor is not None:
                        ordens = [*ordens, *self.trocas_setor.do_sinal(con, s["gravacao"], len(ordens))]
            except BancoForaDoAr as e:
                log.warning("sinal do coletor recebido com o banco fora do ar (%s)", e)
        return {"ok": True, "pedido": pedido, "gravacoes": ordens}

    @staticmethod
    def _achar(con, pedido=None, inicio=None, extraido_em=None):
        """A linha de uma leitura do coletor: pelo pedido que ela atende, pelo começo ou pelo cache que ela gerou."""
        for onde, valor in (("id = %s AND origem = 'pedido'", pedido), ("inicio = %s", inicio),
                            ("extraido_em = %s", extraido_em)):
            if valor is None:
                continue
            r = con.execute(f"SELECT id, situacao FROM sincronizacoes WHERE {onde} ORDER BY id DESC LIMIT 1",
                            [valor]).fetchone()
            if r:
                return r
        return None

    def _conciliar(self, con, s: dict) -> None:
        if s["recusado"]:
            con.execute("UPDATE sincronizacoes SET situacao = 'recusado', erro = %s WHERE id = %s AND situacao = "
                        "'aguardando'", [s["recusado"]["motivo"], s["recusado"]["pedido"]])
        a, atual = s["andamento"], None
        if a:
            situacao = "enviando" if a["fase"] == "enviando" else "lendo"
            r = self._achar(con, a["pedido"], a["inicio"])
            if not r:  # um pedido feito quando a leitura já tinha começado: ela o atende
                r = con.execute("SELECT id, situacao FROM sincronizacoes WHERE situacao = 'aguardando' ORDER BY id "
                                "LIMIT 1").fetchone()
            if r:
                atual = r[0]
                con.execute("UPDATE sincronizacoes SET inicio = %s, situacao = %s, erro = NULL WHERE id = %s AND "
                            "situacao IN ('aguardando', 'lendo', 'enviando', 'expirado')", [a["inicio"], situacao, atual])
            else:
                atual = con.execute("INSERT INTO sincronizacoes (origem, situacao, inicio) VALUES (%s, %s, %s) "
                                    "RETURNING id", [a["origem"], situacao, a["inicio"]]).fetchone()[0]
        vistas = {}
        for u in reversed(s["ultimas"]):  # da mais antiga para a mais nova
            chave = (u["resultado"], u["fim"], u["enviado_em"], u["erro"], u["tamanho"])
            vistas[u["inicio"]] = chave
            if self._vistas.get(u["inicio"]) == chave:
                continue
            situacao = {"feito": "feito", "falhou": "falhou", "envio_pendente": "enviando"}[u["resultado"]]
            r = self._achar(con, u["pedido"], u["inicio"], u["extraido_em"])
            recebido = u["enviado_em"] if situacao == "feito" else None
            if r:
                feita = r[1] == "feito"  # o site já recebeu o pacote: o sinal não desfaz isso
                con.execute(
                    "UPDATE sincronizacoes SET inicio = %s, fim = %s, duracao = COALESCE(%s, duracao), extraido_em = "
                    "COALESCE(%s, extraido_em), data_ref = COALESCE(%s, data_ref), tamanho = COALESCE(%s, tamanho), "
                    "erro = %s, situacao = %s, recebido_em = COALESCE(recebido_em, %s) WHERE id = %s",
                    [u["inicio"], u["fim"], u["duracao"], u["extraido_em"], u["data_ref"], u["tamanho"],
                     None if feita or situacao == "feito" else u["erro"], "feito" if feita else situacao, recebido, r[0]])
            else:
                con.execute(
                    "INSERT INTO sincronizacoes (origem, situacao, inicio, fim, duracao, extraido_em, data_ref, tamanho, "
                    "erro, recebido_em) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    [u["origem"], situacao, u["inicio"], u["fim"], u["duracao"], u["extraido_em"], u["data_ref"],
                     u["tamanho"], None if situacao == "feito" else u["erro"], recebido])
        self._vistas = vistas
        # Aberta sem o coletor estar nela: ele parou no meio (docker stop, queda de energia).
        esperando_envio = {u["inicio"] for u in s["ultimas"] if u["resultado"] == "envio_pendente"}
        for id_, inicio in con.execute("SELECT id, inicio FROM sincronizacoes WHERE situacao IN ('lendo', 'enviando')"
                                       ).fetchall():
            if id_ != atual and inicio not in esperando_envio:
                con.execute("UPDATE sincronizacoes SET situacao = 'falhou', erro = %s WHERE id = %s", [INTERROMPIDA, id_])

    def _expirar(self, con) -> None:
        con.execute("UPDATE sincronizacoes SET situacao = 'expirado', erro = %s WHERE situacao = 'aguardando' AND "
                    "pedido_em < %s", [EXPIROU, self._agora() - dt.timedelta(seconds=EXPIRA_PEDIDO)])

    # --- o recebimento dos dados -------------------------------------------------------------------------------------
    def recebido(self, info: dict, tamanho: int | None = None) -> None:
        """O site acabou de trocar os dados pelo pacote que chegou: a sincronização dele fica feita. Pacote do coletor
        antigo (sem sinal) ou do computador da empresa ganha a linha aqui."""
        if not self.vps:
            return
        agora, extraido = self._agora(), info.get("extraido_em")
        do_coletor = info.get("origem") == "coletor"
        with self._trava, self.banco.conexao() as con:
            r = None
            if extraido:
                r = con.execute("SELECT id FROM sincronizacoes WHERE extraido_em = %s ORDER BY id DESC LIMIT 1",
                                [extraido]).fetchone()
            if not r and do_coletor:  # a leitura em andamento, que o sinal já contou
                r = con.execute("SELECT id FROM sincronizacoes WHERE situacao IN ('lendo', 'enviando') ORDER BY id "
                                "DESC LIMIT 1").fetchone()
            if r:
                con.execute("UPDATE sincronizacoes SET recebido_em = %s, extraido_em = %s, data_ref = %s, tamanho = "
                            "COALESCE(%s, tamanho), situacao = 'feito', erro = NULL WHERE id = %s",
                            [agora, extraido, info.get("data_ref"), tamanho, r[0]])
            else:
                con.execute("INSERT INTO sincronizacoes (origem, situacao, inicio, extraido_em, data_ref, tamanho, "
                            "recebido_em) VALUES (%s, 'feito', %s, %s, %s, %s, %s)",
                            ["agenda" if do_coletor else "pc", _momento(info.get("banco_copia")), extraido,
                             info.get("data_ref"), tamanho, agora])
            con.execute("DELETE FROM sincronizacoes WHERE criado_em < %s", [agora - dt.timedelta(days=DIAS_GUARDAR)])

    # --- o pedido ----------------------------------------------------------------------------------------------------
    def _pode_pedir(self, con, agora: dt.datetime) -> tuple[bool, str | None, dt.datetime | None]:
        """(pode, por que não, a partir de quando pode)."""
        if self._sinal_em is None:
            return False, "o coletor ainda não deu sinal ao site", None
        if (agora - self._sinal_em).total_seconds() > SEM_SINAL:
            return False, f"o coletor não dá sinal desde {self._sinal_em.astimezone():%d/%m às %H:%M}", None
        if con.execute("SELECT 1 FROM sincronizacoes WHERE situacao IN ('aguardando', 'lendo', 'enviando') LIMIT 1"
                       ).fetchone():
            return False, "já há uma sincronização em andamento", None
        intervalo = dt.timedelta(minutes=self._sinal["intervalo_pedido_min"])
        ultima = con.execute("SELECT max(COALESCE(fim, recebido_em)) FROM sincronizacoes WHERE situacao = 'feito' AND "
                             "origem <> 'pc'").fetchone()[0]
        if ultima and agora < ultima + intervalo:
            libera = ultima + intervalo
            return False, (f"a última leitura terminou às {ultima.astimezone():%H:%M}; dá para pedir outra a partir "
                           f"das {libera.astimezone():%H:%M}"), libera
        return True, None, None

    def pedir(self, usuario: dict) -> dict:
        if not self.vps:
            raise ValueError("neste computador os dados vêm da cópia do banco: a sincronização com o ERP é pedida no site")
        with self._trava, self.banco.conexao() as con:
            agora = self._agora()
            self._expirar(con)
            pode, motivo, _ = self._pode_pedir(con, agora)
            if not pode:
                raise ValueError(f"Não deu para pedir a sincronização: {motivo}.")
            con.execute("INSERT INTO sincronizacoes (origem, situacao, pedido_em, pedido_por, pedido_por_nome) VALUES "
                        "('pedido', 'aguardando', %s, %s, %s)", [agora, usuario["id"], usuario.get("nome") or usuario["login"]])
        log.info("%s pediu uma sincronização com o ERP", usuario["login"])
        return self.situacao(usuario)

    # --- a página ----------------------------------------------------------------------------------------------------
    def _dados(self) -> dict:
        info = self.cache.info
        try:
            recebido = dt.datetime.fromtimestamp(self.cache.arquivo.stat().st_mtime).isoformat(timespec="seconds")
        except OSError:
            recebido = None
        return {"lido_em": info.get("banco_copia"), "extraido_em": info.get("extraido_em"),
                "data_ref": info.get("data_ref"), "recebido_em": recebido,
                "origem": "coletor" if info.get("origem") == "coletor" else "pc"}

    def situacao(self, usuario: dict) -> dict:
        """Tudo o que a página mostra."""
        admin, dados = eh_admin(usuario), self._dados()
        if not self.vps:
            return {"modo": "local", "admin": admin, "dados": dados}
        agora = self._agora()
        with self._trava:
            s, sinal_em = self._sinal, self._sinal_em
            with self.banco.conexao() as con:
                self._expirar(con)
                linhas = [_linha(r) for r in con.execute(
                    f"SELECT {COLUNAS} FROM sincronizacoes ORDER BY COALESCE(inicio, pedido_em, recebido_em, criado_em) "
                    f"DESC, id DESC LIMIT {MAX_HISTORICO}").fetchall()]
                pode, motivo, libera = self._pode_pedir(con, agora)
        ligado = sinal_em is not None and (agora - sinal_em).total_seconds() <= SEM_SINAL
        coletor = None
        if s:
            coletor = {"sinal_em": hora(sinal_em), "ligado": ligado, "agenda": s["agenda"], "proxima": hora(s["proxima"]),
                       "intervalo_pedido_min": s["intervalo_pedido_min"], "erro": s["erro"],
                       "nova_tentativa": hora(s["nova_tentativa"])}
        aberta = next((x for x in reversed(linhas) if x["situacao"] in ("aguardando", "lendo", "enviando")), None)
        andamento = None
        if aberta:
            a = (s or {}).get("andamento") if ligado else None
            esperado = (a or {}).get("esperado") or next((x["duracao"] for x in linhas if x["duracao"]), ESPERADO_PADRAO)
            andamento = {"id": aberta["id"], "origem": aberta["origem"], "pedido_por": aberta["pedido_por"],
                         "fase": aberta["situacao"], "pedido_em": aberta["pedido_em"], "inicio": aberta["inicio"],
                         "esperado": esperado, "consultas": (a or {}).get("consultas"), "total": (a or {}).get("total"),
                         "erro": aberta["erro"]}
        if andamento:
            codigo = "sincronizando"
        elif not s and dados["origem"] != "coletor":
            codigo = "sem_coletor"  # os dados chegam do computador da empresa, e nenhum coletor deu sinal
        elif not ligado:
            codigo = "sem_sinal"
        elif s["erro"]:
            codigo = "falha"
        elif (s["marco"] and (agora - s["marco"]).total_seconds() > ATRASO and (_momento(dados["extraido_em"]) or agora)
              < s["marco"] - dt.timedelta(minutes=s["intervalo_pedido_min"])):
            codigo = "atrasado"
        else:
            codigo = "em_dia"
        return {"modo": "vps", "admin": admin, "agora": hora(agora), "situacao": codigo, "dados": dados,
                "coletor": coletor, "andamento": andamento, "historico": linhas,
                "pode_pedir": admin and pode, "motivo": motivo, "libera_em": hora(libera)}
