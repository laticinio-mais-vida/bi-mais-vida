"""Custo pessoal (página Custo Pessoal do RH): o custo da folha de cada pessoa e de cada setor, montado com os extratos
mensais da folha (o "Extrato Mensal" da Yacon Contabilidade, um PDF por empregador) no lugar da planilha "CUSTO PESSOAL"
que o RH preenchia à mão.

De onde vem cada coluna (decidido com o RH em dezembro de 2026):
- As verbas (salário, adicionais, horas extras, comissão...) são os proventos do extrato, pelo código do evento
  (COLUNAS). Cada verba fica sempre na mesma coluna, em todos os setores (na planilha, a coluna M era DSR numa aba e
  periculosidade em outra); insalubridade e periculosidade têm coluna própria. Provento de código que não está em
  nenhuma lista entra em "Outros proventos" e a página avisa, para alguém classificar.
- Férias e rescisão pagas no mês não entram no custo do mês: o custo leva a provisão (1/12 de férias, 1/3 e 1/12 de
  13º, como na planilha). Elas aparecem à parte, na coluna "Férias e rescisão pagas", fora do total.
- Os encargos usam as taxas do extrato, não percentuais fixos: a do FGTS de cada pessoa (o FGTS dela sobre a base de
  FGTS: 8%, ou 2% no aprendiz) e a do INSS da empresa (parte da empresa, RAT e terceiros, que o extrato só dá por
  empregador, sobre a base total do extrato sem o pró-labore: na Laticínio, 20% + 1,5% + 5,2% = 26,7%; na Fazenda,
  só terceiros). A planilha usava 26,2% fixo. As taxas valem sobre a mesma base das
  provisões, como na planilha: aplicadas ao FGTS e ao INSS inteiros do mês, as férias pagas (já provisionadas)
  contariam duas vezes. A multa rescisória é a provisão de 40% do FGTS, como na planilha.
- Os dias de afastamento que o extrato paga e desconta de volta (desconto 8801) saem do salário: o custo deles é zero.
- As despesas e horas extras "por fora" do rodapé da planilha (energia, telefone, horas do ponto) ficam de fora.
- O pró-labore (evento 9380) e os setores de SETORES_A_PARTE aparecem à parte, fora do total geral.

O setor não vem no extrato: fica em rh_cadastro, pelo CPF (bi/migracoes/057_rh_custo_pessoal.sql). Ele vem do
relatório de funcionários do Magis (importar_setores) ou é escolhido na página; o "grupo" (a aba da planilha antiga,
para a tela "como a planilha") vem da planilha de custo pessoal de um mês anterior (importar_grupos) ou da página.
Pessoa sem setor aparece em "Sem setor" até alguém escolher. Só o site guarda os extratos (ativo).
"""
from __future__ import annotations

import datetime as dt
import difflib
import hashlib
import io
import json
import logging
import re
import unicodedata
import zipfile

from .banco import hora
from .planilhas import _abas, _linhas, _strings

log = logging.getLogger("bi.custo_pessoal")

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGINAS = 300
MAX_PLANILHA = 10 * 1024 * 1024
AVISO_PC = ("Os extratos do custo pessoal ficam no site (bi.maisvida.cloud): envie e consulte por lá. Neste computador "
            "a página só mostra este aviso.")
SEM_SETOR = "Sem setor"
SETORES_A_PARTE = ("Funcionários Mauro Sergio",)  # funcionários pessoais do Mauro, na folha da Fazenda
PRO_LABORE = ("9380",)

# As colunas do custo, na ordem da planilha: (id, título, códigos dos eventos de provento). As duas últimas, novas.
COLUNAS = [
    ("salario", "Salário Pgto", ("8781", "160", "9180", "8785", "8869", "8698", "896")),
    ("salario_familia", "Salário Família", ("995",)),
    ("ajuda_custo", "Ajuda de Custo", ("700", "750")),
    ("trienio", "Triênio/Quinquênio", ("92", "93", "219")),
    ("gratificacao", "Gratificação/Prêmio", ("740", "228", "4590", "240")),
    ("feriado", "Feriado", ("580", "204", "212")),
    ("he100", "Horas 100%/Domingo", ("550", "590")),
    ("he50", "Horas Extras 50%", ("510",)),
    ("dsr", "D.S.R.", ("8125", "8924", "1990", "9662")),
    ("adicional_noturno", "Adicional Noturno", ("120",)),
    ("comissao", "Comissão", ("620", "37")),
    ("insalubridade", "Insalubridade", ("15", "60")),
    ("periculosidade", "Periculosidade", ("149", "80", "8058")),
    ("outros", "Outros proventos", ()),
]
FERIAS_PAGAS = ("8783", "931", "932", "8800", "805", "806", "807", "808", "809", "846", "940", "8112", "8189", "8190",
                "8197", "8198", "8417")
RESCISAO = ("28", "29", "64", "811", "816", "817", "819", "820", "8126", "8156", "8158", "8169", "8550", "8552", "8553",
            "9591", "9592", "9596", "9598", "9600", "9602")
FORA_DO_CUSTO = set(FERIAS_PAGAS) | set(RESCISAO)
ESTORNOS = {"8801": "salario"}  # descontos que devolvem um provento: saem da coluna dele
CODIGO_COLUNA = {c: k for k, _, cods in COLUNAS for c in cods}
# As colunas da conta, depois das verbas: (id, título).
CONTA = [("total_verbas", "Total verbas"), ("ferias", "Férias (1/12)"), ("terco", "1/3 Férias"),
         ("decimo", "13º Salário (1/12)"), ("inss", "INSS empresa"), ("fgts", "FGTS"), ("multa", "Multa rescisória"),
         ("total", "Total folha"), ("encargos_pct", "% encargos"), ("fora", "Férias e rescisão pagas")]
SOMAVEIS = [k for k, _, _ in COLUNAS] + [k for k, _ in CONTA if k != "encargos_pct"] + ["salario_contratual"]

VAL = r"\d{1,3}(?:\.\d{3})*,\d{2}"
SITUACOES = (r"(Trabalhando|Férias|Ferias|Demitido|Afastad\w*.*|Doença.*|Licença.*|Salário.*|Aviso.*|Transferid\w*"
             r"|Aposentad\w*.*|Mandato.*|Outros.*)")
R_PESSOA = re.compile(r"(Empr\.|Contr): (\d\d/\d\d/\d{4})Adm:([\d.\-]+)")
R_AMBOS = re.compile(rf"^(\d+) (.+?) (\d+) ({VAL}) ([PDI])([PDI])({VAL})({VAL}) (.+) ({VAL})$")
R_ESQ = re.compile(rf"^(\d+) (.+?) ([PDI])({VAL})({VAL})$")
R_DIR = re.compile(rf"^(\d+) ({VAL}) ([PDI])(.+) ({VAL})$")
R_INSS = {  # o resumo "FGTS, PIS e ISS / INSS" do fim do extrato (as linhas vêm misturadas com as do FGTS)
    "empresa": re.compile(rf"(?:^|\d)Empresa: ({VAL})"),
    "rat": re.compile(rf"RAT: ({VAL})"),
    "terceiros": re.compile(rf"Terceiros: ({VAL})"),
    "senai": re.compile(rf"Adicional ao SENAI: ({VAL})"),
    "contribuintes": re.compile(rf"(?:^|\d)Contribuintes: ({VAL})"),
    "base_total": re.compile(rf"Base total: ({VAL})"),
}


def _num(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def digitos(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def normalizar(nome) -> str:
    """O nome sem acento, em maiúsculas e sem espaços sobrando (para comparar nomes escritos de jeitos diferentes)."""
    nome = re.sub(r"\(.*?\)", "", str(nome or ""))
    nome = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().upper()
    return " ".join(nome.split())


def competencia_de(texto) -> dt.date:
    """'2026-11', '11/2026' ou uma data -> o primeiro dia do mês. Outra coisa -> ValueError."""
    if isinstance(texto, dt.date):
        return texto.replace(day=1)
    s = str(texto or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})(?:-\d{1,2})?", s) or re.fullmatch(r"(\d{1,2})/(\d{4})", s)
    if not m:
        raise ValueError(f"competência inválida: {texto!r} (use AAAA-MM)")
    a, b = m.groups()
    ano, mes = (int(a), int(b)) if len(a) == 4 else (int(b), int(a))
    if not 1 <= mes <= 12 or not 2000 <= ano <= 2100:
        raise ValueError(f"competência inválida: {texto!r}")
    return dt.date(ano, mes, 1)


# ---------------------------------------------------------------- leitura do PDF

def linhas_do_pdf(conteudo: bytes) -> list[str]:
    """As linhas de texto das páginas, remontadas pela posição na página (a ordem que a pypdf dá mistura as colunas do
    extrato). Arquivo que não é PDF, grande demais ou que não abre -> ValueError."""
    if not conteudo:
        raise ValueError("escolha o PDF do extrato mensal")
    if len(conteudo) > MAX_BYTES:
        raise ValueError(f"o arquivo passou de {MAX_BYTES // (1024 * 1024)} MB")
    if not conteudo.lstrip()[:5].startswith(b"%PDF"):
        raise ValueError("o arquivo não é um PDF")
    from pypdf import PdfReader  # só aqui: o resto do painel não precisa dela
    from pypdf.errors import PdfReadError
    try:
        leitor = PdfReader(io.BytesIO(conteudo))
        if leitor.is_encrypted:
            raise ValueError("o PDF tem senha; gere o extrato de novo sem senha")
        if len(leitor.pages) > MAX_PAGINAS:
            raise ValueError(f"o PDF tem mais de {MAX_PAGINAS} páginas: não parece o extrato mensal")
        saida = []
        for pagina in leitor.pages:
            itens = []

            def visitar(texto, cm, tm, fonte, tamanho):
                t = texto.strip()
                if t:
                    itens.append((round(tm[5] * cm[3] + cm[5]), tm[4] * cm[0] + cm[4], t))

            pagina.extract_text(visitor_text=visitar)
            grupos: dict[int, list] = {}
            for y, x, t in itens:  # o que está na mesma altura (2 pontos de folga) é uma linha
                chave = next((k for k in grupos if abs(k - y) <= 2), y)
                grupos.setdefault(chave, []).append((x, t))
            saida += [" ".join(t for _, t in sorted(grupos[y])) for y in sorted(grupos, reverse=True)]
        return saida
    except (PdfReadError, KeyError, TypeError, AttributeError, IndexError, OSError) as e:
        log.info("extrato que não abriu: %s", e)
        raise ValueError("não deu para abrir o PDF; gere o extrato de novo") from None


def ler_linhas(linhas: list[str]) -> dict:
    """O extrato lido: empresa, documento (CNPJ ou CPF, só dígitos), estabelecimento, competência (AAAA-MM), as pessoas
    (com os eventos: código, descrição, tipo P/D/I, valor e referência) e o INSS da empresa. Não é o extrato mensal ->
    ValueError."""
    d = {"empresa": None, "documento": None, "estabelecimento": "", "competencia": None, "pessoas": [],
         "inss": {k: 0.0 for k in R_INSS}, "avisos": []}
    atual, resumo = None, False
    for s in linhas:
        if s.startswith("Empresa:") and d["empresa"] is None:
            d["empresa"] = " ".join(s.split("Página")[0].replace("Empresa:", "").split())
        elif (s.startswith("CNPJ:") or s.startswith("CPF:")) and d["documento"] is None:
            d["documento"] = digitos(s.split("Emissão")[0])
        elif s.startswith("Competência:") and d["competencia"] is None:
            m = re.search(r"(\d{2})/(\d{4})", s)
            d["competencia"] = f"{m.group(2)}-{m.group(1)}" if m else None
        elif re.match(r"^(Filiais|Serviços): \d+$", s) and not d["estabelecimento"]:
            d["estabelecimento"] = s
        if s.startswith("Totais por Centro de Custos"):
            resumo = True  # daqui em diante é o resumo do empregador, não de uma pessoa
        if resumo:
            for k, r in R_INSS.items():
                m = r.search(s)
                if m:
                    d["inss"][k] = _num(m.group(1))
            continue
        m = R_PESSOA.search(s)
        if m and "Adm:" in s:
            resto = " ".join(R_PESSOA.sub(" ", s).replace("CPF:Situação:", " ").split())
            p = re.match(rf"^(\d+) (.+?) {SITUACOES}$", resto)
            atual = {"codigo": p.group(1) if p else "", "nome": (p.group(2) if p else resto).strip(),
                     "situacao": p.group(3) if p else "", "admissao": m.group(2), "cpf": digitos(m.group(3)),
                     "pro_labore": m.group(1) == "Contr", "cargo": "", "salario": 0.0, "proventos": 0.0,
                     "descontos": 0.0, "liquido": 0.0, "base_inss": 0.0, "base_fgts": 0.0, "fgts": 0.0,
                     "eventos": []}
            d["pessoas"].append(atual)
            continue
        if atual is None:
            continue
        if s.startswith("Cargo:"):
            m = re.match(rf"Cargo: \d+ (.+?) ({VAL})Salário:", s)
            if m:
                atual.update(cargo=m.group(1).strip(), salario=_num(m.group(2)))
            continue
        if s.startswith("ND:"):
            m = re.search(rf"Proventos: ({VAL}).*Descontos: ({VAL}).*Líquido: ({VAL})", s)
            if m:
                atual.update(proventos=_num(m.group(1)), descontos=_num(m.group(2)), liquido=_num(m.group(3)))
            continue
        if s.startswith("NF:"):
            m = re.search(rf"Base INSS: ({VAL})", s)
            atual["base_inss"] = _num(m.group(1)) if m else 0.0
            m = re.search(rf"Base IRRF:({VAL}) ({VAL})", s)  # o primeiro número é a base do FGTS
            atual["base_fgts"] = _num(m.group(1)) if m else atual["base_inss"]
            m = re.search(rf"Valor FGTS: ({VAL})", s)
            atual["fgts"] = _num(m.group(1)) if m else 0.0
            continue
        m = R_AMBOS.match(s)
        if m:  # dois eventos na linha: o da esquerda e o da direita (os valores vêm trocados de lugar)
            c1, d1, c2, v2, t2, t1, v1, r1, d2, r2 = m.groups()
            atual["eventos"] += [[c1, d1.strip(), t1, _num(v1), _num(r1)], [c2, d2.strip(), t2, _num(v2), _num(r2)]]
            continue
        m = R_ESQ.match(s)
        if m:
            c, desc, t, v, r = m.groups()
            atual["eventos"].append([c, desc.strip(), t, _num(v), _num(r)])
            continue
        m = R_DIR.match(s)
        if m:
            c, v, t, desc, r = m.groups()
            atual["eventos"].append([c, desc.strip(), t, _num(v), _num(r)])
            continue
        if re.match(r"^\d+ ", s):
            d["avisos"].append(f"{atual['nome']}: linha de evento não lida ({s[:80]})")
    if not d["pessoas"] or not d["documento"] or not d["competencia"]:
        raise ValueError("o PDF não parece o Extrato Mensal da folha (não achei a competência, o CNPJ ou as pessoas)")
    for p in d["pessoas"]:  # a soma dos proventos lidos tem de bater com a do extrato
        lidos = sum(e[3] for e in p["eventos"] if e[2] == "P")
        if abs(lidos - p["proventos"]) > 0.05:
            d["avisos"].append(f"{p['nome']}: os proventos lidos ({lidos:.2f}) não batem com o total do extrato "
                               f"({p['proventos']:.2f})")
    return d


def ler_extrato(conteudo: bytes) -> dict:
    return ler_linhas(linhas_do_pdf(conteudo))


# ---------------------------------------------------------------- a conta

def patronal(inss: dict) -> float:
    """O INSS da empresa sobre os empregados: parte da empresa, RAT, terceiros e o adicional do SENAI (o dos
    contribuintes, sobre o pró-labore, fica com o pró-labore)."""
    return sum(inss.get(k) or 0.0 for k in ("empresa", "rat", "terceiros", "senai"))


def taxa_inss(extrato: dict) -> float:
    """A taxa do INSS da empresa: o INSS dela (patronal) sobre a base total do extrato sem a do pró-labore. Não serve a
    soma das bases de cada pessoa: ela para no teto do INSS (a parte do empregado), e a empresa paga sobre a remuneração
    inteira (o "Excedente" do resumo)."""
    base = (extrato["inss"].get("base_total") or 0.0) - sum(p["base_inss"] for p in extrato["pessoas"] if p["pro_labore"])
    if base <= 0:  # sem o resumo: a soma das bases das pessoas
        base = sum(p["base_inss"] for p in extrato["pessoas"] if not p["pro_labore"])
    return patronal(extrato["inss"]) / base if base else 0.0


def unidade_de(extrato: dict) -> str:
    """O nome da empresa na tela: a razão social e, na filial, o número dela ("Filiais: 1" é a matriz)."""
    nome = " ".join(w.lower() if w.lower() in ("de", "da", "do", "das", "dos", "e") else w.capitalize()
                    for w in str(extrato["empresa"]).split())
    m = re.search(r"(\d+)$", extrato.get("estabelecimento") or "")
    return f"{nome} · filial {m.group(1)}" if m and m.group(1) != "1" else nome


def custo_da_pessoa(p: dict, fator_inss: float) -> dict:
    """As colunas do custo de uma pessoa do extrato. fator_inss: a taxa do INSS da empresa (o INSS da empresa sobre a
    base de INSS dos empregados do extrato)."""
    v = {k: 0.0 for k, _, _ in COLUNAS}
    v["fora"], outros = 0.0, []
    for codigo, descricao, tipo, valor, _ref in p["eventos"]:
        if tipo == "D" and codigo in ESTORNOS:
            v[ESTORNOS[codigo]] -= valor
            continue
        if tipo != "P" or codigo in PRO_LABORE:
            continue
        if codigo in FORA_DO_CUSTO:
            v["fora"] += valor
        elif codigo in CODIGO_COLUNA:
            v[CODIGO_COLUNA[codigo]] += valor
        else:
            v["outros"] += valor
            outros.append(f"{codigo} {descricao}")
    verbas = sum(v[k] for k, _, _ in COLUNAS)
    base = verbas - v["salario_familia"] - v["ajuda_custo"]  # a base das provisões, como na planilha
    base_fgts = p.get("base_fgts") or p["base_inss"]
    taxa_fgts = p["fgts"] / base_fgts if base_fgts else 0.08
    if not 0.015 <= taxa_fgts <= 0.085:  # na rescisão, o FGTS do mês leva o rescisório: vale a taxa normal
        taxa_fgts = 0.08
    fgts = max(base, 0) * taxa_fgts
    v.update(total_verbas=verbas, ferias=base / 12, decimo=base / 12, inss=max(base, 0) * fator_inss, fgts=fgts,
             multa=fgts * 0.4)
    v["terco"] = v["ferias"] / 3
    v["total"] = verbas + sum(v[k] for k in ("ferias", "terco", "decimo", "inss", "fgts", "multa"))
    v["encargos_pct"] = (v["total"] - verbas) / v["total"] if v["total"] else 0.0
    return {"valores": {k: round(x, 2) if k != "encargos_pct" else x for k, x in v.items()}, "outros": outros}


def montar(extratos: list[dict], cadastro: dict[str, dict]) -> dict:
    """A tabela da competência: uma linha por pessoa de cada extrato, com o setor e o grupo do cadastro (pelo CPF), as
    linhas à parte (pró-labore e SETORES_A_PARTE) e os avisos. extratos: os dados de rh_extratos (com id e unidade)."""
    linhas, pro_labore, avisos = [], [], []
    a_parte = {normalizar(s) for s in SETORES_A_PARTE}
    for e in extratos:
        fator = taxa_inss(e)
        avisos += [f"{e['unidade']}: {a}" for a in e.get("avisos") or []]
        for p in e["pessoas"]:
            if p["pro_labore"]:
                valor = sum(x[3] for x in p["eventos"] if x[2] == "P" and x[0] in PRO_LABORE)
                pro_labore.append({"nome": p["nome"], "unidade": e["unidade"], "valor": round(valor, 2),
                                   "inss": round(e["inss"].get("contribuintes") or 0.0, 2)})
                continue
            c = custo_da_pessoa(p, fator)
            cad = cadastro.get(p["cpf"]) or {}
            setor = cad.get("setor") or SEM_SETOR
            linhas.append({"cpf": p["cpf"], "nome": p["nome"], "cargo": p["cargo"], "situacao": p["situacao"],
                           "admissao": p["admissao"], "unidade": e["unidade"], "id_extrato": e["id"],
                           "setor": setor, "grupo": cad.get("grupo") or SEM_SETOR,
                           "a_parte": normalizar(setor) in a_parte, "salario_contratual": p["salario"],
                           **c["valores"]})
            if c["outros"]:
                avisos.append(f"{p['nome']}: provento sem coluna, somado em Outros proventos ({', '.join(c['outros'])})")
    linhas.sort(key=lambda x: (x["unidade"], normalizar(x["setor"]), normalizar(x["nome"])))
    return {"linhas": linhas, "pro_labore": pro_labore, "avisos": avisos}


def somar(linhas: list[dict]) -> dict:
    t = {k: round(sum(x.get(k) or 0.0 for x in linhas), 2) for k in SOMAVEIS}
    t["encargos_pct"] = (t["total"] - t["total_verbas"]) / t["total"] if t["total"] else 0.0
    t["pessoas"] = len(linhas)
    return t


def agrupar(linhas: list[dict], visao: str) -> list[dict]:
    """Os grupos da tela e do Excel. visao "setor": empresa › setor (com o subtotal de cada empresa); "grupo": as abas
    da planilha antiga. Os de SETORES_A_PARTE ficam fora (vão à parte). "Sem setor" por último."""
    chave = "grupo" if visao == "grupo" else "setor"
    contam = [x for x in linhas if not x["a_parte"]]
    ordem = lambda nome: (nome == SEM_SETOR, normalizar(nome))  # noqa: E731
    if chave == "grupo":
        nomes = sorted({x["grupo"] for x in contam}, key=ordem)
        return [{"nome": n, "linhas": [x for x in contam if x["grupo"] == n],
                 "total": somar([x for x in contam if x["grupo"] == n])} for n in nomes]
    saida = []
    for u in sorted({x["unidade"] for x in contam}):
        da = [x for x in contam if x["unidade"] == u]
        setores = [{"nome": s, "linhas": [x for x in da if x["setor"] == s], "total": somar([x for x in da if x["setor"] == s])}
                   for s in sorted({x["setor"] for x in da}, key=ordem)]
        saida.append({"nome": u, "setores": setores, "total": somar(da)})
    return saida


# ---------------------------------------------------------------- planilhas que o RH envia

def _ler_xlsx(conteudo: bytes):
    """As abas de um .xlsx: (nome, linhas como {índice da coluna: valor}). Não é planilha -> ValueError."""
    if not conteudo:
        raise ValueError("escolha a planilha (.xlsx)")
    if len(conteudo) > MAX_PLANILHA:
        raise ValueError(f"a planilha passou de {MAX_PLANILHA // (1024 * 1024)} MB")
    try:
        z = zipfile.ZipFile(io.BytesIO(conteudo))
        strings = _strings(z)
        return [(nome, list(_linhas(z, caminho, strings))) for nome, caminho in _abas(z)]
    except (zipfile.BadZipFile, KeyError, IndexError, ValueError) as e:
        log.info("planilha que não abriu: %s", e)
        raise ValueError("não deu para abrir a planilha; salve como .xlsx e envie de novo") from None


def _cabecalho(linhas, *pedidas):
    """A primeira linha com todas as colunas pedidas (pelo texto normalizado): (posição da linha, {pedida: coluna})."""
    for i, celulas in enumerate(linhas):
        achadas = {normalizar(v): c for c, v in celulas.items()}
        if all(p in achadas for p in pedidas):
            return i, {p: achadas[p] for p in pedidas}
    return None, None


def setores_da_planilha(conteudo: bytes) -> list[dict]:
    """O relatório de funcionários do Magis (.xlsx com as colunas CPF, Setor e o nome, "Nome Completo do Funcionario"):
    [{cpf, nome, setor}]."""
    for _aba, linhas in _ler_xlsx(conteudo):
        i, col = _cabecalho(linhas, "CPF", "SETOR")
        if i is None:
            continue
        coluna_nome = next((c for c, v in linhas[i].items() if "NOME" in normalizar(v)), None)
        saida = []
        for celulas in linhas[i + 1:]:
            cpf, setor = digitos(celulas.get(col["CPF"])), " ".join(str(celulas.get(col["SETOR"]) or "").split())
            if len(cpf) == 11 and setor:
                saida.append({"cpf": cpf, "nome": " ".join(str(celulas.get(coluna_nome) or "").split()),
                              "setor": setor[:120]})
        return saida
    raise ValueError("a planilha não tem as colunas CPF e Setor (o relatório de funcionários do Magis)")


def grupos_da_planilha(conteudo: bytes) -> list[dict]:
    """A planilha de custo pessoal de um mês anterior: [{aba, nome}] de cada pessoa de cada aba (a linha de títulos tem
    "Funcionario"; as linhas de total e as abas TOTAL e Planilha1 ficam de fora)."""
    saida = []
    for aba, linhas in _ler_xlsx(conteudo):
        if normalizar(aba) in ("TOTAL", "PLANILHA1"):
            continue
        i, col = _cabecalho(linhas, "FUNCIONARIO")
        if i is None:
            continue
        for celulas in linhas[i + 1:]:
            nome = " ".join(str(celulas.get(col["FUNCIONARIO"]) or "").split())
            if nome and not normalizar(nome).startswith("TOTAL") and not re.fullmatch(r"[\d.,\s]*", nome):
                saida.append({"aba": " ".join(aba.split())[:120], "nome": nome})
    if not saida:
        raise ValueError("a planilha não tem abas com a coluna Funcionario (a planilha de custo pessoal)")
    return saida


def casar_nomes(nomes: list[str], pessoas: dict[str, str]) -> dict[str, tuple[str, bool] | None]:
    """Cada nome da planilha -> (o CPF da pessoa dos extratos, se o nome é igual) ou None se não achou. Vale o nome
    igual; depois, o nome curto cujas palavras estão todas no de uma só pessoa (com o mesmo primeiro nome, como
    "PABLO DELGADO"); por último, o nome bem parecido (erro de digitação). pessoas: {nome normalizado: cpf}."""
    saida = {}
    for nome in nomes:
        n = normalizar(nome)
        if n in pessoas:
            saida[nome] = (pessoas[n], True)
            continue
        palavras = n.split()
        contem = [k for k in pessoas if palavras and k.split()[0] == palavras[0] and set(palavras) <= set(k.split())]
        if len(contem) == 1:
            saida[nome] = (pessoas[contem[0]], False)
            continue
        parecido = difflib.get_close_matches(n, list(pessoas), 1, 0.85)
        saida[nome] = (pessoas[parecido[0]], False) if parecido else None
    return saida


# ---------------------------------------------------------------- o banco

class CustoPessoal:
    """Os extratos (rh_extratos) e o cadastro de setores (rh_cadastro). ativo: o site, que grava e lê; no PC (False)
    a página só avisa que eles ficam no site."""

    def __init__(self, banco, ativo: bool):
        self.banco = banco
        self.ativo = ativo

    def _conferir(self):
        if not self.ativo:
            raise ValueError(AVISO_PC)

    def competencias(self) -> list[str]:
        with self.banco.conexao() as con:
            return [r[0].strftime("%Y-%m") for r in con.execute(
                "SELECT DISTINCT competencia FROM rh_extratos ORDER BY competencia DESC").fetchall()]

    def cadastro(self, con=None) -> dict[str, dict]:
        def ler(c):
            return {r[0]: {"cpf": r[0], "nome": r[1], "setor": r[2], "grupo": r[3]} for r in c.execute(
                "SELECT cpf, nome, setor, grupo FROM rh_cadastro").fetchall()}
        if con is not None:
            return ler(con)
        with self.banco.conexao() as c:
            return ler(c)

    def _extratos(self, con, competencia: dt.date) -> list[dict]:
        saida = []
        for id_, dados, em, por in con.execute(
                "SELECT id, dados, enviado_em, enviado_por_nome FROM rh_extratos WHERE competencia = %s "
                "ORDER BY empresa, estabelecimento", [competencia]).fetchall():
            d = dados if isinstance(dados, dict) else json.loads(dados)
            saida.append({**d, "id": id_, "unidade": unidade_de(d), "enviado_em": hora(em),
                          "enviado_por": por or "usuário excluído"})
        return saida

    def tabela(self, competencia=None) -> dict:
        """A competência pedida (ou a mais recente): os extratos enviados, as linhas, os grupos das duas visões, o que
        vai à parte, quem está sem setor e os avisos."""
        if not self.ativo:
            return {"ativo": False, "aviso": AVISO_PC}
        competencias = self.competencias()
        if competencia in (None, ""):
            if not competencias:
                return {"ativo": True, "competencias": [], "competencia": None, "extratos": [], "linhas": [],
                        "setores": [], "grupos": [], "pendentes": [], "pro_labore": [], "a_parte": [], "avisos": [],
                        **self._colunas()}
            competencia = competencias[0]
        comp = competencia_de(competencia)
        with self.banco.conexao() as con:
            extratos = self._extratos(con, comp)
            cadastro = self.cadastro(con)
            # as empresas que já mandaram extrato até este mês e não têm o dele: "Extrato de <empresa> faltando"
            faltando = [unidade_de({"empresa": r[0], "estabelecimento": r[1]}) for r in con.execute(
                "SELECT e.empresa, e.estabelecimento FROM rh_empregadores e WHERE e.primeira_competencia <= %s AND "
                "NOT EXISTS (SELECT 1 FROM rh_extratos x WHERE x.competencia = %s AND x.documento = e.documento AND "
                "x.estabelecimento = e.estabelecimento) ORDER BY e.empresa, e.estabelecimento", [comp, comp]).fetchall()]
        r = montar(extratos, cadastro)
        a_parte = [x for x in r["linhas"] if x["a_parte"]]
        pendentes = [{"cpf": x["cpf"], "nome": x["nome"], "cargo": x["cargo"], "unidade": x["unidade"],
                      "setor": None if x["setor"] == SEM_SETOR else x["setor"],
                      "grupo": None if x["grupo"] == SEM_SETOR else x["grupo"]}
                     for x in r["linhas"] if x["setor"] == SEM_SETOR or x["grupo"] == SEM_SETOR]
        return {
            "ativo": True, "competencias": competencias, "competencia": comp.strftime("%Y-%m"),
            "extratos": [{"id": e["id"], "unidade": e["unidade"], "competencia": e["competencia"],
                          "pessoas": len(e["pessoas"]), "enviado_em": e["enviado_em"],
                          "enviado_por": e["enviado_por"], "inss_empresa": round(patronal(e["inss"]), 2)}
                         for e in extratos],
            "linhas": r["linhas"], "pro_labore": r["pro_labore"], "a_parte": a_parte, "avisos": r["avisos"],
            "faltando": faltando,
            "pendentes": pendentes, "total": somar([x for x in r["linhas"] if not x["a_parte"]]),
            "setores": sorted({c["setor"] for c in cadastro.values() if c["setor"]} | set(SETORES_A_PARTE),
                              key=normalizar),
            "grupos": sorted({c["grupo"] for c in cadastro.values() if c["grupo"]}, key=normalizar),
            **self._colunas(),
        }

    @staticmethod
    def _colunas() -> dict:
        return {"colunas": [{"id": k, "titulo": t} for k, t, _ in COLUNAS],
                "conta": [{"id": k, "titulo": t} for k, t in CONTA]}

    def enviar(self, usuario: dict, conteudo: bytes) -> dict:
        """Lê o extrato e grava (no lugar do da mesma competência, empregador e estabelecimento). Devolve o que foi lido
        e se trocou um anterior."""
        self._conferir()
        d = ler_extrato(conteudo)
        comp = competencia_de(d["competencia"])
        sha = hashlib.sha256(conteudo).hexdigest()
        with self.banco.conexao() as con:
            antes = con.execute("SELECT id FROM rh_extratos WHERE competencia = %s AND documento = %s AND "
                                "estabelecimento = %s", [comp, d["documento"], d["estabelecimento"]]).fetchone()
            con.execute(
                "INSERT INTO rh_extratos (competencia, documento, estabelecimento, empresa, arquivo_sha256, dados, "
                "enviado_por, enviado_por_nome) VALUES (%s, %s, %s, %s, %s, %s::jsonb, "
                "(SELECT id FROM usuarios WHERE id = %s), %s) ON CONFLICT (competencia, documento, estabelecimento) "
                "DO UPDATE SET empresa = excluded.empresa, arquivo_sha256 = excluded.arquivo_sha256, "
                "dados = excluded.dados, enviado_em = now(), enviado_por = excluded.enviado_por, "
                "enviado_por_nome = excluded.enviado_por_nome",
                [comp, d["documento"], d["estabelecimento"], d["empresa"], sha, json.dumps(d, ensure_ascii=False),
                 usuario["id"], usuario["nome"]])
            # a empresa fica conhecida (para o aviso de extrato faltando nos meses seguintes, mesmo se este for excluído)
            con.execute("INSERT INTO rh_empregadores (documento, estabelecimento, empresa, primeira_competencia) "
                        "VALUES (%s, %s, %s, %s) ON CONFLICT (documento, estabelecimento) DO UPDATE SET "
                        "empresa = excluded.empresa, primeira_competencia = least(rh_empregadores.primeira_competencia, "
                        "excluded.primeira_competencia)", [d["documento"], d["estabelecimento"], d["empresa"], comp])
            # quem ainda não está no cadastro entra sem setor (aparece em "Sem setor" para alguém escolher)
            for p in d["pessoas"]:
                if not p["pro_labore"] and len(p["cpf"]) == 11:
                    con.execute("INSERT INTO rh_cadastro (cpf, nome, atualizado_por_nome) VALUES (%s, %s, %s) "
                                "ON CONFLICT (cpf) DO NOTHING", [p["cpf"], p["nome"], usuario["nome"]])
        return {"competencia": comp.strftime("%Y-%m"), "unidade": unidade_de(d), "pessoas": len(d["pessoas"]),
                "substituiu": antes is not None, "avisos": d["avisos"]}

    def excluir(self, id_) -> None:
        self._conferir()
        try:
            id_ = int(id_)
        except (TypeError, ValueError):
            raise ValueError("extrato inválido") from None
        with self.banco.conexao() as con:
            if con.execute("DELETE FROM rh_extratos WHERE id = %s RETURNING id", [id_]).fetchone() is None:
                raise ValueError("esse extrato não existe mais")

    def salvar_cadastro(self, usuario: dict, itens) -> int:
        """[{cpf, nome, setor?, grupo?}]: grava o setor e o grupo de cada um (só os campos que vierem; vazio limpa)."""
        self._conferir()
        if not isinstance(itens, list) or not itens or len(itens) > 2000:
            raise ValueError("nada para gravar")
        n = 0
        with self.banco.conexao() as con:
            for it in itens:
                if not isinstance(it, dict):
                    raise ValueError("item inválido")
                cpf = digitos(it.get("cpf"))
                if len(cpf) != 11:
                    raise ValueError(f"CPF inválido: {it.get('cpf')!r}")
                campos = {}
                for k in ("setor", "grupo"):
                    if k in it:
                        v = " ".join(str(it[k] or "").split())
                        if len(v) > 120:
                            raise ValueError(f"o {k} passou de 120 letras")
                        campos[k] = v or None
                if not campos:
                    continue
                nome = " ".join(str(it.get("nome") or "").split()) or cpf
                sets = ", ".join(f"{k} = excluded.{k}" for k in campos)
                con.execute(
                    f"INSERT INTO rh_cadastro (cpf, nome, {', '.join(campos)}, atualizado_por_nome) VALUES "
                    f"(%s, %s, {', '.join(['%s'] * len(campos))}, %s) ON CONFLICT (cpf) DO UPDATE SET {sets}, "
                    "atualizado_em = now(), atualizado_por_nome = excluded.atualizado_por_nome",
                    [cpf, nome, *campos.values(), usuario["nome"]])
                n += 1
        return n

    def importar_setores(self, usuario: dict, conteudo: bytes) -> dict:
        """O relatório de funcionários do Magis: grava o setor de cada CPF (o grupo fica como está)."""
        self._conferir()
        itens = setores_da_planilha(conteudo)
        return {"gravados": self.salvar_cadastro(usuario, [{k: x[k] for k in ("cpf", "nome", "setor")} for x in itens])
                if itens else 0, "lidos": len(itens)}

    def importar_grupos(self, usuario: dict, conteudo: bytes) -> dict:
        """A planilha de custo pessoal de um mês anterior: cada nome de cada aba é ligado à pessoa dos extratos com o
        nome igual ou bem parecido, e a aba vira o grupo dela. Devolve quantos foram ligados e os nomes sem par."""
        self._conferir()
        itens = grupos_da_planilha(conteudo)
        with self.banco.conexao() as con:
            pessoas = {}
            for (dados,) in con.execute("SELECT dados FROM rh_extratos ORDER BY competencia").fetchall():
                d = dados if isinstance(dados, dict) else json.loads(dados)
                pessoas.update({normalizar(p["nome"]): p["cpf"] for p in d["pessoas"] if not p["pro_labore"]})
        if not pessoas:
            raise ValueError("envie antes os extratos: a planilha é ligada às pessoas deles pelo nome")
        par = casar_nomes([x["nome"] for x in itens], pessoas)
        gravar = {}
        # o nome igual vale mais que o parecido: a linha com o nome errado não tira a pessoa certa da aba dela
        for x in sorted((x for x in itens if par[x["nome"]]), key=lambda x: par[x["nome"]][1]):
            cpf = par[x["nome"]][0]
            gravar[cpf] = {"cpf": cpf, "nome": x["nome"], "grupo": x["aba"]}
        n = self.salvar_cadastro(usuario, list(gravar.values())) if gravar else 0
        return {"gravados": n, "lidos": len(itens), "sem_par": sorted({x["nome"] for x in itens if not par[x["nome"]]})}
