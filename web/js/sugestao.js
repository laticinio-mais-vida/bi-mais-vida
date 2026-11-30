// Página Sugestão de Metas: a meta do mês seguinte de cada vendedor, por produto (as páginas "Sugestão de Meta BA/ES"
// do Power BI). A conta fica no servidor (bi/sugestao.py); aqui é a apresentação: cartões, gráfico, tabela por produto
// (no BA também por área), o resumo dos vendedores e o passo a passo. O administrador ajusta a meta de volume de uma
// linha da conta (no BA, o produto dentro da área; no ES, o produto) e grava pela barra Salvar (bi/ajustes.py).
import { api, esc, fmt, icone, animarContadores, animarEntradas, ligarTooltips, guardar, ler, toast } from "./util.js";
import { colunasLinha } from "./graficos.js";
import { ligarCaptura } from "./relatorio.js";
import { ligarTelaCheia, sairTelaCheia } from "./telacheia.js";
import { multiSelecao } from "./multiselecao.js";

const MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const ORIGEM = { ajuste: "ajustado à mão", fixo: "número fixo", automatico: "pelos dias de atendimento" };

let ctx = null;
let ligouDocumento = false;
let filtroV = null, itensV = [];  // a lista de vendedores (multiselecao.js) e as opções dela
// vendedores: os escolhidos no filtro ([] = todos, a página soma os escolhidos).
// rasc: os ajustes de volume ainda não salvos ({"vendedor:área:produto": {v, a, p, volume (null = volta à fórmula),
// formula, salvo, preco, ...}}), do estado e mês de rascDe; linhas: as linhas ajustáveis da tabela desenhada.
// medida: o que o gráfico Evolução mostra ("volume" ou "faturamento"), guardada como a visão da tabela.
const estado = { estado: null, mes: null, vendedores: [], area: null, visao: "produtos", produto: null,
                 medida: "volume", abertas: new Set(), dados: null, pedido: 0, rasc: {}, rascDe: null, linhas: {} };
const escolhidos = (d) => d.filtros.vendedores || [];

export function sugestaoTemAlteracoes() { return Object.keys(estado.rasc).length > 0; }

export function montarSugestao(container, contexto) {
  ctx = contexto;
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const salvo = ler("mv-sugestao", {});
  const inteiro = (t) => (/^\d+$/.test(t || "") ? Number(t) : null);
  const ids = (t) => [...new Set((t || "").split(",").map(Number).filter((n) => Number.isInteger(n) && n > 0))];
  estado.estado = q.get("e") || salvo.e || null;
  estado.mes = /^\d{4}-\d{2}$/.test(q.get("m") || "") ? q.get("m") : null;
  estado.vendedores = ids(q.get("v"));  // v=98 (o link antigo) ou v=98,113
  estado.area = inteiro(q.get("a"));
  estado.visao = (q.get("t") || salvo.t) === "areas" ? "areas" : "produtos";
  estado.medida = salvo.g === "faturamento" ? "faturamento" : "volume";
  estado.produto = null;
  estado.dados = null;
  estado.rasc = {};
  estado.rascDe = null;

  container.innerHTML = `
    <div class="controles entra" style="--i:0">
      <div class="proj-titulo"><span class="proj-icone">${icone("foguete")}</span>
        <div><b>Sugestão de metas</b><small id="s-sub">a meta do mês seguinte, por vendedor e produto</small></div></div>
      <div class="filtros">
        <div class="seg-mini" role="group" aria-label="Estado" id="s-estado"></div>
        <div id="s-vendedores" title="Vendedores: marque um ou mais (nenhum = todos)"></div>
        <label class="campo" title="Área comercial"><span class="ic-campo">${icone("mapa")}</span><select id="s-area" aria-label="Área comercial"></select></label>
        <label class="campo" title="Mês da meta (o mês base é o anterior)"><span class="ic-campo">${icone("calendario")}</span><select id="s-mes" aria-label="Mês da meta"></select></label>
        <button class="btn btn-limpar" type="button" id="s-limpar" hidden>${icone("x")}Limpar filtros</button>
        ${ctx.admin ? `<a class="btn btn-config" href="#/config-sugestao" title="Crescimento desejado, tetos e os faturamentos das áreas do BA">${icone("ajustes")}<span>Configurar</span></a>` : ""}
      </div>
    </div>
    <div id="s-avisos"></div>
    <div id="s-conteudo"><div class="grade secao">
      <div class="kpis n4 sug-kpis"><div class="esqueleto" style="height:200px"></div><div class="esqueleto" style="height:200px"></div><div class="esqueleto" style="height:200px"></div><div class="esqueleto" style="height:200px"></div></div>
      <div class="esqueleto" style="height:380px"></div></div>
    </div>
    <div class="barra-salvar" id="s-barra" data-acompanha-tela-cheia>
      <span id="s-barra-n">Ajustes não salvos</span>
      <button class="btn" type="button" id="s-descartar">Descartar</button>
      <button class="btn primario" type="button" id="s-salvar">${icone("disco")}Salvar ajustes</button>
    </div>`;

  container.querySelector("#s-estado").addEventListener("click", (e) => {
    const b = e.target.closest("[data-estado]");
    if (!b || b.dataset.estado === estado.estado || !descartarSePreciso()) return;
    estado.estado = b.dataset.estado;
    escolherVendedores([]);
  });
  itensV = [];
  filtroV = multiSelecao(container.querySelector("#s-vendedores"), {
    rotulo: "Vendedores", icone: "usuario", todos: "Todos os vendedores", plural: "vendedores",
    busca: "Buscar vendedor ou código", itens: [], selecionados: estado.vendedores, nomesAte: 2,
    aoAplicar: (lista) => escolherVendedores(lista),
  });
  container.querySelector("#s-area").addEventListener("change", (e) => { estado.area = e.target.value ? Number(e.target.value) : null; carregar(); });
  container.querySelector("#s-mes").addEventListener("change", (e) => {
    if (!descartarSePreciso()) { e.target.value = estado.mes; return; }
    estado.mes = e.target.value;
    carregar();
  });
  container.querySelector("#s-limpar").addEventListener("click", () => escolherVendedores([]));
  container.querySelector("#s-conteudo").addEventListener("click", aoClicar);
  if (!ligouDocumento) {  // no documento: em tela cheia, a tabela sai de #s-conteudo
    ligouDocumento = true;
    document.addEventListener("input", aoDigitar);
    document.addEventListener("click", (e) => {
      const m = e.target.closest("[data-medida]");  // também em tela cheia, quando o cartão sai de #s-conteudo
      if (m) return escolherMedida(m.dataset.medida);
      const b = e.target.closest("[data-aj-limpar]");
      if (!b) return;
      definirAjuste(b.dataset.ajLimpar, null);
      const inp = document.querySelector(`input[data-aj="${b.dataset.ajLimpar}"]`);
      if (inp) inp.value = "";
    });
  }
  container.querySelector("#s-salvar").addEventListener("click", salvarAjustes);
  container.querySelector("#s-descartar").addEventListener("click", () => {
    estado.rasc = {};
    atualizarBarra();
    if (estado.dados) trocarTabela(estado.dados);
  });
  carregar();
}

// Trocar de estado ou de mês perde os ajustes não salvos (eles são daquele estado e mês): pergunta antes.
function descartarSePreciso() {
  if (!sugestaoTemAlteracoes()) return true;
  if (!confirm("Descartar os ajustes de volume que ainda não foram salvos?")) return false;
  estado.rasc = {};
  atualizarBarra();
  return true;
}

export function recarregarSugestao() { if (ctx) carregar(true); }

// Troca os vendedores do filtro (a lista, o resumo, Limpar, o estado) e volta para todas as áreas.
function escolherVendedores(lista) {
  estado.vendedores = [...lista].sort((a, b) => a - b);
  estado.area = null;
  filtroV?.definir(itensV, estado.vendedores);
  carregar();
}

function atualizarUrl() {
  guardar("mv-sugestao", { e: estado.estado, t: estado.visao, g: estado.medida });
  if (!location.hash.startsWith("#/sugestao")) return; // trocou de página enquanto carregava
  const p = new URLSearchParams();
  if (estado.estado) p.set("e", estado.estado);
  if (estado.mes) p.set("m", estado.mes);
  if (estado.vendedores.length) p.set("v", estado.vendedores.join(","));
  if (estado.area) p.set("a", estado.area);
  if (estado.visao === "areas") p.set("t", "areas");
  history.replaceState(null, "", `#/sugestao${p.toString() ? "?" + p : ""}`);
  document.getElementById("s-limpar").hidden = !estado.vendedores.length && !estado.area;
}

async function carregar(silencioso = false) {
  const conteudo = document.getElementById("s-conteudo");
  if (!conteudo) return;
  const pedido = ++estado.pedido;
  sairTelaCheia();
  if (estado.dados) conteudo.classList.add("recarregando");
  atualizarUrl();
  try {
    const p = new URLSearchParams();
    if (estado.estado) p.set("estado", estado.estado);
    if (estado.mes) p.set("mes", estado.mes);
    if (estado.vendedores.length) p.set("vendedores", estado.vendedores.join(","));
    if (estado.area) p.set("area", estado.area);
    const d = await api(`/api/sugestao?${p}`);
    if (pedido !== estado.pedido) return;
    estado.dados = d;
    estado.estado = d.estado;
    estado.mes = d.mes.meta;
    estado.vendedores = escolhidos(d);
    estado.area = d.filtros.area;
    if (estado.rascDe !== `${d.estado}|${d.mes.meta}`) estado.rasc = {};  // os ajustes são do estado e mês
    estado.rascDe = `${d.estado}|${d.mes.meta}`;
    atualizarBarra();
    if (estado.produto && !d.grafico.produtos[estado.produto]) estado.produto = null;
    atualizarUrl();
    preencherFiltros(d);
    ctx.subtitulo(d);
    document.getElementById("s-avisos").innerHTML = (d.avisos || [])
      .map((a) => `<div class="aviso">${icone("alerta")}<span>${esc(a)}</span></div>`).join("");
    conteudo.innerHTML = render(d);
    posRender(conteudo, d);
  } catch (e) {
    if (pedido !== estado.pedido) return;
    if (e.status === 400 && (estado.vendedores.length || estado.area || estado.mes)) {
      // filtro guardado de outro acesso ou de outro estado: volta para o padrão
      estado.vendedores = [];
      filtroV?.limpar();
      estado.area = null;
      estado.mes = null;
      estado.rasc = {};
      atualizarBarra();
      toast(e.message, "erro");
      return carregar(silencioso);
    }
    if (e.status === 403) {
      conteudo.innerHTML = `<div class="cartao secao vazio">${icone("cadeado")}<p>${esc(e.message)}</p></div>`;
      return;
    }
    conteudo.innerHTML = `<div class="cartao secao vazio">${icone("alerta")}<p>Não foi possível carregar: ${esc(e.message)}</p></div>`;
    if (!silencioso) toast(e.message, "erro");
  } finally {
    if (pedido === estado.pedido) conteudo.classList.remove("recarregando");
  }
}

function preencherFiltros(d) {
  const op = d.opcoes;
  document.getElementById("s-estado").innerHTML = d.estados.map((e) =>
    `<button type="button" data-estado="${e}" class="${e === d.estado ? "ativo" : ""}" aria-pressed="${e === d.estado}">${e}</button>`).join("");
  // no BA, as equipes BA e Edir viram grupos (marcar o grupo marca a equipe toda); no ES, uma lista só
  const equipes = [...new Set(op.vendedores.map((v) => v.equipe))];
  const nomeEquipe = (e) => `Equipe ${e === "EDIR" ? "Edir" : e}`;
  itensV = op.vendedores.map((v) => ({ id: v.id, nome: v.nome, grupo: v.equipe, detalhe: `código ${v.id}` }));
  filtroV.definir(itensV, escolhidos(d), equipes.map((e) => ({ id: e, nome: equipes.length > 1 ? nomeEquipe(e) : "" })));
  document.getElementById("s-area").innerHTML = `<option value="">Todas as áreas</option>` +
    op.areas.map((a) => `<option value="${a.id}"${a.id === d.filtros.area ? " selected" : ""}>${esc(a.nome)}</option>`).join("");
  document.getElementById("s-mes").innerHTML = op.meses.map((m) =>
    `<option value="${m.valor}"${m.valor === d.mes.meta ? " selected" : ""}>Meta de ${esc(m.rotulo)}</option>`).join("");
  document.getElementById("s-sub").textContent = `meta de ${d.mes.rotulo_meta}, pela base de ${d.mes.rotulo_base}`;
}

// ---------- apoio ----------
const sinal = (v, d = 1) => (v == null || !isFinite(v) ? "—" : `${v > 0.00005 ? "+" : v < -0.00005 ? "−" : ""}${fmt.pct(Math.abs(v), d)}`);
const volume = (v, u) => (v == null ? "—" : `${fmt.num(v, 1)}${u ? ` <small class="fraco un">${esc(u)}</small>` : ""}`);

function variacao(v) {
  if (v == null || !isFinite(v)) return "";
  const sobe = v >= 0;
  return `<span class="chip-variacao ${sobe ? "sobe" : "desce"}">${icone(sobe ? "tendencia" : "abaixo")}${sobe ? "+" : "−"}${fmt.pct(Math.abs(v))}</span>`;
}

function nomeVendedor(d) {
  const ids = escolhidos(d);
  if (!ids.length) return `todos os vendedores do ${d.estado}`;
  const nomes = ids.map((id) => d.opcoes.vendedores.find((v) => v.id === id)?.nome || `vendedor ${id}`);
  return nomes.length <= 3 ? nomes.join(", ") : `${nomes.length} vendedores do ${d.estado}`;
}

function descricaoFiltro(d) {
  const area = d.filtros.area ? d.opcoes.areas.find((a) => a.id === d.filtros.area)?.nome || `área ${d.filtros.area}` : null;
  return [nomeVendedor(d), area].filter(Boolean).join(" · ");
}

// ---------- estrutura ----------
function render(d) {
  let h = "";
  if (d.cartoes) {
    h += `<section class="kpis secao n4 sug-kpis">${kpis(d)}</section>`;
    h += cartaoGrafico(d, 5);
    h += tabela(d, 6);
  } else {
    h += `<section class="cartao secao vazio entra" style="--i:1">${icone("caixa")}<p>Sem vendas em ${esc(d.mes.rotulo_base)} (o mês base) para ${esc(descricaoFiltro(d))}: não há o que sugerir.</p></section>`;
  }
  h += resumo(d, 7);
  h += comoCalcula(d, 8);
  return h;
}

function posRender(raiz, d) {
  ligarCaptura(raiz);
  ligarTelaCheia(raiz);
  animarContadores(raiz);
  animarEntradas(raiz);
  ligarTooltips(raiz);
  desenharGrafico(d);
  pintarAjustes();
}

function aoClicar(e) {
  const d = estado.dados;
  if (!d) return;
  if (e.target.closest("input[data-aj], [data-aj-limpar]")) return;  // ajustar a meta não escolhe o produto do gráfico
  const v = e.target.closest("[data-vendedor]");
  if (v) {  // clique: só ele (de novo: todos); Ctrl+clique: junta ao filtro ou tira dele
    const id = Number(v.dataset.vendedor), atual = estado.vendedores;
    escolherVendedores(e.ctrlKey || e.metaKey
      ? (atual.includes(id) ? atual.filter((x) => x !== id) : [...atual, id])
      : (atual.length === 1 && atual[0] === id ? [] : [id]));
    return;
  }
  const visao = e.target.closest("[data-visao]");
  if (visao) {
    if (visao.dataset.visao === estado.visao) return;
    estado.visao = visao.dataset.visao;
    atualizarUrl();
    trocarTabela(d);
    return;
  }
  if (e.target.closest("[data-abrir-todas]")) {
    const todas = estado.abertas.size < d.areas.length;
    estado.abertas = new Set(todas ? d.areas.map((a) => a.id) : []);
    trocarTabela(d);
    return;
  }
  const area = e.target.closest("tr.area-cab");
  if (area) {
    const id = Number(area.dataset.area);
    if (estado.abertas.has(id)) estado.abertas.delete(id); else estado.abertas.add(id);
    const grupo = area.closest("tbody");
    grupo.classList.toggle("aberto", estado.abertas.has(id));
    area.querySelector(".sug-abrir")?.setAttribute("aria-expanded", estado.abertas.has(id));
    return;
  }
  if (e.target.closest("[data-limpar-produto]")) {
    escolherProduto(null);
    return;
  }
  const prod = e.target.closest("tr[data-produto]");
  if (prod) escolherProduto(prod.dataset.produto === estado.produto ? null : prod.dataset.produto);
}

function escolherProduto(id) {
  estado.produto = id;
  const raiz = document.getElementById("s-conteudo");
  raiz.querySelectorAll("tr[data-produto]").forEach((tr) => tr.classList.toggle("sel", tr.dataset.produto === id));
  desenharGrafico(estado.dados);
}

function escolherMedida(medida) {
  if (!estado.dados || medida === estado.medida || !["volume", "faturamento"].includes(medida)) return;
  estado.medida = medida;
  guardar("mv-sugestao", { e: estado.estado, t: estado.visao, g: estado.medida });
  document.querySelectorAll("[data-medida]").forEach((b) => {
    b.classList.toggle("ativo", b.dataset.medida === medida);
    b.setAttribute("aria-pressed", b.dataset.medida === medida);
  });
  desenharGrafico(estado.dados);
}

// ---------- cartões ----------
function kpi({ i, cor, ic, rotulo, valor, contar, meta, rodape = [], extra = "" }) {
  return `
  <article class="cartao kpi kpi-simples entra" style="--i:${i};--cor:${cor}">
    <div class="kpi-cab"><span class="kpi-rotulo"><span class="kpi-icone">${icone(ic)}</span>${rotulo}</span>${extra}</div>
    <div class="kpi-corpo"><div>
      <div class="kpi-valor"${contar != null ? ` data-contar="${contar}" data-fmt="moeda"` : ""}>${valor}</div>
      <div class="kpi-meta">${meta}</div>
    </div></div>
    ${rodape.length ? `<div class="kpi-rodape">${rodape.map(([a, b]) => `<div class="linha-r"><span>${a}</span><b>${b}</b></div>`).join("")}</div>` : ""}
  </article>`;
}

function kpis(d) {
  const c = d.cartoes, p = d.parametros, m = d.mes;
  // a meta lançada dos escolhidos (sem filtro de área): a soma, quando todos têm uma
  const sel = d.filtros.area ? [] : d.resumo.filter((r) => escolhidos(d).includes(r.id));
  const lancada = sel.length && sel.every((r) => r.meta_lancada != null) ? sel.reduce((a, r) => a + r.meta_lancada, 0) : null;
  const rotuloLancada = sel.every((r) => r.aprovada) ? (sel.length > 1 ? "Metas aprovadas (soma)" : "Meta aprovada")
    : sel.length > 1 ? "Metas lançadas (soma)" : "Meta lançada na planilha";
  const tt = `<div class='tt-t'>Meta sugerida sobre a base</div>${fmt.moeda(c.meta_rs)} contra ${fmt.moeda(c.base_rs)} em ${esc(m.curto_base)} (volume × o mesmo preço médio)`;
  const meta = kpi({
    i: 1, cor: "var(--s-fat)", ic: "alvo", rotulo: "Meta sugerida", valor: "R$ 0", contar: c.meta_rs,
    extra: `<span data-tt="${esc(tt)}">${variacao(c.crescimento_total)}</span>`,
    meta: `para <b>${esc(m.rotulo_meta)}</b> · ${esc(descricaoFiltro(d))}`,
    rodape: [
      [`Base de ${esc(m.curto_base)} (mesma conta)`, fmt.moeda(c.base_rs)],
      ...(lancada != null ? [[rotuloLancada, fmt.moeda(lancada)]] : []),
      ["Produtos com meta", fmt.num(d.produtos.length)],
    ],
  });
  const saz = kpi({
    i: 2, cor: "var(--s-out)", ic: "calendario", rotulo: "Sazonalidade", valor: sinal(c.sazonalidade),
    meta: `ritmo de <b>${esc(p.meta_ly)}</b> sobre <b>${esc(p.base_ly)}</b>, por faturamento${c.exata ? "" : " · média ponderada"}`,
    rodape: [["Teto", `+${fmt.pct(p.teto_sazonalidade, 0)}`], ["Queda no ano passado", "reduz a meta"]],
  });
  const fat = d.dias
    ? kpi({ i: 3, cor: "var(--k-cli)", ic: "relogio", rotulo: "Dias úteis", valor: `${fmt.dias(d.dias.base)} → ${fmt.dias(d.dias.meta)}`,
            meta: `dias úteis do ES em <b>${esc(m.curto_base)}</b> e <b>${esc(m.curto_meta)}</b>`,
            rodape: [["Efeito na meta", sinal(c.efeito_faturamentos)]] })
    : kpi({ i: 3, cor: "var(--k-cli)", ic: "relogio", rotulo: "Faturamentos", valor: sinal(c.efeito_faturamentos),
            meta: `efeito do nº de faturamentos de cada área, <b>${esc(m.curto_base)}</b> → <b>${esc(m.curto_meta)}</b>`,
            rodape: [["Conta", "dias de atendimento + calendário"]] });
  const cre = kpi({
    i: 4, cor: "var(--s-mus)", ic: "tendencia", rotulo: "Crescimento proposto", valor: sinal(c.crescimento),
    meta: `${fmt.pct(p.crescimento, 0)} no ano menos o acumulado${c.exata ? "" : " · média ponderada"}`,
    rodape: [[`Acumulado ${esc(p.acumulado.de)}–${esc(p.acumulado.ate)}`, sinal(c.acumulado)], ["Faixa", `0% a +${fmt.pct(p.teto_crescimento, 0)}`]],
  });
  return meta + saz + fat + cre;
}

// ---------- gráfico ----------
function cartaoGrafico(d, i) {
  return `
  <section class="cartao secao entra" style="--i:${i}" id="s-cartao-grafico">
    <div class="cartao-cab"><div>
      <h3>${icone("grafico")}Evolução<span class="sug-g-produto" id="s-g-produto"></span></h3>
      <p class="sub" id="s-g-sub"></p>
    </div><div class="sug-g-acoes"><span id="s-g-acao"></span>
      <div class="seg-mini" role="group" aria-label="Mostrar o gráfico em">${[["volume", "Volume"], ["faturamento", "Faturamento"]].map(([k, n]) =>
        `<button type="button" data-medida="${k}" class="${estado.medida === k ? "ativo" : ""}" aria-pressed="${estado.medida === k}">${n}</button>`).join("")}
      </div></div></div>
    <div class="legenda">
      <span class="item"><span class="quadro" style="--c:var(--s-fat)"></span>${d.grafico.ano}</span>
      <span class="item"><span class="quadro" style="--c:var(--s-ritmo)"></span>${d.grafico.ano - 1}</span>
      <span class="item"><span class="traco" style="--c:var(--acento)"></span>Sazonalidade (eixo da direita)</span>
    </div>
    <div class="grafico" id="g-sugestao" style="margin-top:6px"></div>
  </section>`;
}

function desenharGrafico(d) {
  const el = document.getElementById("g-sugestao");
  if (!el || !d.cartoes) return;
  const id = estado.produto;
  const fat = estado.medida === "faturamento" && d.grafico.faturamento;  // em R$: vendas − devoluções que descontam
  const g = fat ? d.grafico.faturamento : d.grafico;
  const s = id ? g.produtos[id] : g.total;
  const prod = id ? d.produtos.find((p) => String(p.id) === id) : null;
  document.getElementById("s-g-produto").textContent = prod ? prod.nome : "";
  document.getElementById("s-g-sub").textContent = fat
    ? (prod
      ? `Faturamento de ${prod.nome} em cada mês (vendas − devoluções que descontam) e a sazonalidade dele de cada mês para o seguinte no ano anterior (por dia útil, sem o teto)`
      : "Faturamento de todos os produtos somados (vendas − devoluções que descontam) · clique num produto da tabela para ver só ele")
    : (prod
      ? `Volume de ${prod.nome} em cada mês e a sazonalidade de cada mês para o seguinte no ano anterior (por dia útil, sem o teto)`
      : "Volume de todos os produtos somados (unidades diferentes, como no Power BI) · clique num produto da tabela para ver só ele");
  document.getElementById("s-g-acao").innerHTML = prod ? `<button class="btn" type="button" data-limpar-produto>${icone("x")}Todos os produtos</button>` : "";
  el.dataset.desenhado = "";
  colunasLinha(el, {
    meses: MESES_CURTOS, atual: s.atual, anterior: s.anterior, linha: s.sazonalidade,
    base: d.grafico.base, meta: d.grafico.meta, unidade: prod ? prod.unidade : "", formato: fat ? fmt.moeda : null,
    nomes: { atual: String(d.grafico.ano), anterior: String(d.grafico.ano - 1), linha: "Sazonalidade para o mês seguinte" },
  });
}

// ---------- tabela ----------
const COLUNAS = [
  ["Volume base", "Volume líquido do mês base (vendas − devoluções que descontam)"],
  ["Faturamentos", "Faturamentos do mês base → do mês da meta (BA: da área; ES: dias úteis)"],
  ["Sazonalidade", "Ritmo do mês da meta sobre o do mês base, no ano passado, por faturamento (teto; queda reduz a meta)"],
  ["Acumulado", "Volume do ano até o mês base sobre o mesmo período do ano passado"],
  ["Cresc. proposto", "O que falta para o crescimento desejado no ano (de 0% até o teto)"],
  ["Meta (volume)", "Volume do mês base ÷ faturamentos × sazonalidade × faturamentos do mês da meta × crescimento proposto, dentro da faixa (piso e teto)"],
  ["Variação", "Meta (volume) sobre o volume base, só nas linhas de produto"],
  ["Preço médio", "Faturamento bruto do mês base ÷ volume vendido (sem descontar devoluções)"],
  ["Meta (R$)", "Meta (volume) × preço médio"],
  ["Faixa", "— a conta ficou entre o piso e o teto · ↑ piso: subiu até o piso · ↓ teto: baixou até o teto · faixa: algum item da soma foi movido · ajuste: a meta é a do administrador"],
];

// chave: a linha que o administrador ajusta (ajustavel); null = só mostra.
function celulas(x, unidade, comVolume = true, chave = null) {
  const fat = x.faturamentos
    ? `${fmt.dias(x.faturamentos.base)} → ${fmt.dias(x.faturamentos.meta)}`
    : `<span data-tt="${esc("<div class='tt-t'>Efeito dos faturamentos</div>as áreas têm números diferentes: média do efeito de cada uma, pelo volume")}">${sinal(x.efeito_faturamentos)}<small class="fraco">efeito</small></span>`;
  const travou = x.sazonalidade_calculada != null && Math.abs(x.sazonalidade_calculada - x.sazonalidade) > 0.00005;
  const saz = sinal(x.sazonalidade) + (travou ? `<small class="fraco sug-calc">calculada ${sinal(x.sazonalidade_calculada)}</small>` : "");
  // na linha ajustável, a variação e a coluna Faixa acompanham o campo (pintarAjuste); data-modo diz o que está desenhado
  const faixa = chave ? ` data-aj-faixa="${chave}" data-modo="${x.linha.ajuste ? "ajuste" : "faixa"}"` : "";
  return `
    <td>${comVolume ? volume(x.volume_base, unidade) : "—"}</td>
    <td>${fat}</td>
    <td>${saz}</td>
    <td>${sinal(x.acumulado)}</td>
    <td>${sinal(x.crescimento)}</td>
    ${chave ? celulaAjuste(chave, unidade) : `<td>${comVolume ? volume(x.meta_volume, unidade) : "—"}${x.ajustes ? marcaAjuste(x, unidade) : ""}</td>`}
    <td${chave ? ` data-aj-var="${chave}"` : ""}>${comVolume ? sinal(x.variacao) : "—"}</td>
    <td>${comVolume ? fmt.moeda2(x.preco) : "—"}</td>
    <td class="sug-meta"${chave ? ` data-aj-rs="${chave}"` : ""}>${fmt.moeda(x.meta_rs)}${comVolume ? "" : `<small class="fraco">base ${fmt.moeda(x.base_rs)}</small>`}</td>
    <td class="sug-faixa-cel"${faixa}>${marcaFaixa(x, unidade)}</td>`;
}

// A coluna Faixa. Linha de uma conta só: o que a faixa fez com a conta (↑ piso, ↓ teto ou —), ou "ajuste" quando a meta
// é a do administrador (ajustada força isso: a célula acompanha o campo enquanto ele digita). Linha que soma várias
// contas: "faixa" se algum item foi movido para cima ou para baixo, senão —.
function marcaFaixa(x, unidade, ajustada = null) {
  const un = unidade ? ` ${esc(unidade)}` : "";
  const f = x.faixa || { piso: 0, teto: 0 };
  if (x.linha) {
    if (ajustada ?? !!x.linha.ajuste) return marcaAjustada();
    const l = x.faixa_linha;
    if (!l || !l.efeito) return "—";
    const sobe = l.efeito === "piso";
    const tt = `<div class='tt-t'>${sobe ? "Subiu até o piso" : "Baixou até o teto"}</div>`
      + `pela conta: ${fmt.num(x.meta_calculada, 1)}${un}<br>recente (média de 3 meses): ${fmt.num(l.recente, 1)}${un}`
      + `<br>ano passado: ${l.ano_passado == null ? "sem venda" : fmt.num(l.ano_passado, 1) + un}`
      + `<br>piso ${fmt.num(l.piso, 1)} · teto ${fmt.num(l.teto, 1)}`;
    return `<span class="sug-faixa ${sobe ? "sobe" : "desce"}" data-tt="${esc(tt)}">${icone(sobe ? "acima" : "abaixo")}${sobe ? "piso" : "teto"}</span>`;
  }
  if (!f.piso && !f.teto) return "—";
  const partes = [f.piso ? `${f.piso} ${f.piso === 1 ? "item subiu" : "itens subiram"} até o piso` : "",
    f.teto ? `${f.teto} ${f.teto === 1 ? "item baixou" : "itens baixaram"} até o teto` : ""].filter(Boolean).join("<br>");
  return `<span class="sug-faixa misto" data-tt="${esc(`<div class='tt-t'>Faixa</div>${partes}`)}">faixa</span>`;
}

const marcaAjustada = () => `<span class="sug-faixa ajuste" title="A meta de volume desta linha é a do administrador">${icone("ajustes")}ajuste</span>`;

function linhaProduto(p, k, filho = false) {
  const chave = ajustavel(p, filho);
  return `<tr data-produto="${p.id}" class="${filho ? "filho " : ""}${String(p.id) === estado.produto ? "sel" : ""}" style="--i:${Math.min(k, 30)}">
    <td class="nome-v">${esc(p.nome)}<small>código ${p.id}${p.unidade ? ` · ${esc(p.unidade)}` : ""}</small></td>${celulas(p, p.unidade, true, chave)}</tr>`;
}

function corpoTabela(d) {
  estado.linhas = {};
  const porArea = d.estado === "BA" && estado.visao === "areas";
  if (!porArea) return `<tbody>${d.produtos.map((p, k) => linhaProduto(p, k)).join("")}</tbody>`;
  return d.areas.map((a, k) => {
    const aberta = estado.abertas.has(a.id);
    const origens = Object.values(a.origem || {}).filter((o) => o && o !== "automatico");
    const chip = origens.length ? `<span class="chip-papel">${esc(ORIGEM[origens[0]])}</span>` : "";
    return `<tbody class="grupo${aberta ? " aberto" : ""}">
      <tr class="area-cab" data-area="${a.id}" style="--i:${Math.min(k, 30)}">
        <td class="nome-v"><button type="button" class="sug-abrir" aria-expanded="${aberta}" aria-label="Abrir ou recolher os produtos">${icone("proximo")}</button>${esc(a.nome)}${chip}
          <small>${a.produtos.length} produto${a.produtos.length === 1 ? "" : "s"} · código ${a.id}</small></td>
        ${celulas(a, "", false)}
      </tr>
      ${a.produtos.map((p, j) => linhaProduto(p, j, true)).join("")}
    </tbody>`;
  }).join("");
}

// O que o administrador faz para ajustar a meta de volume, no subtítulo da tabela. Sem vendedor escolhido, só a linha
// de um vendedor só tem campo; a que soma vários pede o filtro de vendedor.
function dicaAjuste(d) {
  if (!ctx.admin || !d.ajustes?.disponivel) return "";
  if (d.estado === "BA" && estado.visao !== "areas") return " · para ajustar a meta de volume, use Por área";
  if (d.estado === "ES" && d.filtros.area) return " · tire o filtro de área para ajustar a meta de volume";
  const linhas = d.estado === "BA" ? d.areas.flatMap((a) => a.produtos) : d.produtos;
  const editaveis = linhas.filter((x) => x.linha).length;
  if (!editaveis) return " · escolha um vendedor para ajustar a meta de volume";
  return ` · digite na meta de volume${d.estado === "BA" ? " de um produto" : ""} para ajustar${
    editaveis < linhas.length ? " (produto de mais de um vendedor: escolha o vendedor)" : ""}`;
}

function tabela(d, i) {
  const ba = d.estado === "BA";
  const c = d.cartoes;
  const fatTotal = d.dias ? `${fmt.dias(d.dias.base)} → ${fmt.dias(d.dias.meta)}` : sinal(c.efeito_faturamentos);
  return `
  <section class="cartao secao entra" style="--i:${i}" id="s-cartao-tabela">
    <div class="cartao-cab">
      <div><h3>${icone("caixa")}Meta por ${ba && estado.visao === "areas" ? "área e produto" : "produto"}</h3>
        <p class="sub">${ba && estado.visao === "areas" ? "Clique numa área para ver os produtos dela" : `Soma ${ba ? "das áreas e " : ""}dos vendedores escolhidos`} · clique num produto para ver o gráfico dele · ordem pela meta em R$${dicaAjuste(d)}</p></div>
      ${ba ? `<div class="sug-acoes">
        ${estado.visao === "areas" ? `<button class="btn" type="button" data-abrir-todas>${icone(estado.abertas.size < d.areas.length ? "expandir" : "recolher")}${estado.abertas.size < d.areas.length ? "Abrir todas" : "Recolher todas"}</button>` : ""}
        <div class="seg-mini" role="group" aria-label="Agrupar a tabela">
          <button type="button" data-visao="produtos" class="${estado.visao === "produtos" ? "ativo" : ""}">Por produto</button>
          <button type="button" data-visao="areas" class="${estado.visao === "areas" ? "ativo" : ""}">Por área</button>
        </div></div>` : ""}
    </div>
    <div class="tabela-rolagem"><table class="dados sug-tabela">
      <thead><tr><th>${ba && estado.visao === "areas" ? "Área / produto" : "Produto"}</th>${COLUNAS.map(([n, t]) => `<th title="${esc(t)}">${n}</th>`).join("")}</tr></thead>
      ${corpoTabela(d)}
      <tfoot><tr><td>Total</td><td>—</td><td>${fatTotal}</td><td>${sinal(c.sazonalidade)}</td><td>${sinal(c.acumulado)}</td>
        <td>${sinal(c.crescimento)}</td><td>—</td><td>—</td><td>—</td><td class="sug-meta">${fmt.moeda(c.meta_rs)}<small class="fraco">base ${fmt.moeda(c.base_rs)}</small></td>
        <td class="sug-faixa-cel">${marcaFaixa(c, "")}</td></tr></tfoot>
    </table></div>
  </section>`;
}

function trocarTabela(d) {
  const velho = document.getElementById("s-cartao-tabela");
  if (!velho) return;
  velho.outerHTML = tabela(d, 0);
  const novo = document.getElementById("s-cartao-tabela");
  novo.classList.remove("entra");
  ligarTelaCheia(novo.parentElement);
  ligarTooltips(novo);
  pintarAjustes();
}

// ---------- ajustes da meta de volume (só o administrador) ----------
// A linha da conta que a página ajusta: no BA, o produto dentro da área (tabela por área); no ES, o produto sem filtro
// de área. Só quando é uma linha só (com todos os vendedores, um produto pode somar vários). Guarda em estado.linhas o
// que o rascunho e a barra usam; devolve a chave ("vendedor:área:produto") ou null.
function ajustavel(x, naArea) {
  const d = estado.dados;
  if (!ctx.admin || !d.ajustes?.disponivel || !x.linha) return null;
  if (d.estado === "BA" ? !naArea : d.filtros.area) return null;
  const chave = `${x.linha.vendedor}:${x.linha.area}:${x.id}`;
  const aj = x.linha.ajuste;
  estado.linhas[chave] = {
    v: x.linha.vendedor, a: x.linha.area, p: x.id, nome: x.nome, unidade: x.unidade, preco: x.linha.preco, vb: x.volume_base,
    formula: x.meta_formula, salvo: aj ? aj.volume : null, quem: aj && aj.salva_por, quando: aj && aj.salva_em,
    faixaHtml: marcaFaixa(x, x.unidade, false),  // a coluna Faixa quando o campo está vazio
  };
  return chave;
}

function celulaAjuste(chave, unidade) {
  const l = estado.linhas[chave];
  const valor = chave in estado.rasc ? estado.rasc[chave].volume : l.salvo;
  return `<td class="sug-aj-cel"><span class="sug-num sug-aj">
      <input type="number" min="0" step="any" inputmode="decimal" data-aj="${chave}"
        value="${valor == null || !isFinite(valor) ? "" : +valor.toFixed(4)}" placeholder="${fmt.num(l.formula, 1)}"
        aria-label="Meta de volume de ${esc(l.nome)}" title="A meta de volume desta linha; vazio = a sugerida pela conta (com a faixa), em cinza">
      <button type="button" class="sug-limpar" data-aj-limpar="${chave}" title="Voltar para a sugerida" aria-label="Voltar para a sugerida" hidden>${icone("x")}</button>
    </span>${unidade ? `<small class="fraco un">${esc(unidade)}</small>` : ""}<small class="fraco sug-aj-nota"></small></td>`;
}

// Linha somada (área, produto de vários vendedores ou de várias áreas) que tem ajuste: a marca, com a sugerida.
function marcaAjuste(x, unidade) {
  const aj = x.linha && x.linha.ajuste;
  const quem = aj ? `ajustada${aj.salva_por ? ` por ${esc(aj.salva_por)}` : ""}${aj.salva_em ? ` em ${fmt.dataHora(aj.salva_em)}` : ""}`
    : `${x.ajustes} linha${x.ajustes === 1 ? "" : "s"} com a meta de volume ajustada pelo administrador`;
  const tt = `<div class='tt-t'>Meta de volume ajustada</div>${quem}<br>sugerida pela conta (com a faixa): ${fmt.num(x.meta_formula, 1)}${unidade ? ` ${esc(unidade)}` : ""}`;
  return `<small class="sug-aj-marca" data-tt="${esc(tt)}">${icone("ajustes")}${x.ajustes > 1 ? `${x.ajustes} ajustes` : "ajustado"}</small>`;
}

function pintarAjustes() {
  document.querySelectorAll("#s-conteudo input[data-aj], .tela-cheia input[data-aj]").forEach((i) => pintarAjuste(i.dataset.aj));
}

// Cor, × e nota da célula e o R$ da linha, sem redesenhar a tabela (o cursor continua no campo).
function pintarAjuste(chave) {
  const l = estado.linhas[chave];
  const inp = document.querySelector(`input[data-aj="${chave}"]`);
  if (!l || !inp) return;
  const r = estado.rasc[chave];
  const valor = r ? r.volume : l.salvo;
  const invalido = valor != null && !(valor >= 0);
  const caixa = inp.closest(".sug-aj");
  caixa.classList.toggle("ajustado", valor != null && !invalido);
  caixa.classList.toggle("rasc", !!r);
  caixa.classList.toggle("invalido", invalido);
  caixa.querySelector("[data-aj-limpar]").hidden = valor == null && !invalido;
  const nota = inp.closest("td").querySelector(".sug-aj-nota");
  nota.textContent = [invalido ? "use um número a partir de zero" : valor != null ? `sugerida ${fmt.num(l.formula, 1)}` : "",
    r ? "falta salvar" : ""].filter(Boolean).join(" · ");
  nota.title = l.salvo != null && l.quem ? `Ajustada por ${l.quem}${l.quando ? ` em ${fmt.dataHora(l.quando)}` : ""}` : "";
  const vol = valor == null ? l.formula : invalido ? null : valor;
  const rs = document.querySelector(`[data-aj-rs="${chave}"]`);
  if (rs) {
    const antes = (l.salvo ?? l.formula) * l.preco;
    rs.innerHTML = `${vol == null ? "—" : fmt.moeda(vol * l.preco)}${r ? `<small class="fraco">era ${fmt.moeda(antes)}</small>` : ""}`;
  }
  const variacao = document.querySelector(`[data-aj-var="${chave}"]`);
  if (variacao) variacao.textContent = vol == null || !(l.vb > 0) ? "—" : sinal(vol / l.vb - 1);
  // a coluna Faixa: "ajuste" com um número no campo, senão o que a faixa fez com a conta (redesenha só quando troca)
  const faixa = document.querySelector(`[data-aj-faixa="${chave}"]`);
  const modo = valor != null && !invalido ? "ajuste" : "faixa";
  if (faixa && faixa.dataset.modo !== modo) {
    faixa.dataset.modo = modo;
    faixa.innerHTML = modo === "ajuste" ? marcaAjustada() : l.faixaHtml;
    ligarTooltips(faixa);
  }
}

function aoDigitar(e) {
  const inp = e.target.closest?.("input[data-aj]");
  if (!inp) return;
  const t = inp.value.trim();
  definirAjuste(inp.dataset.aj, t === "" ? (inp.validity.badInput ? NaN : null) : Number(t));
}

// volume null = volta para a fórmula; igual ao gravado = sem alteração.
function definirAjuste(chave, volume) {
  const l = estado.linhas[chave];
  if (!l) return;
  const igual = volume == null ? l.salvo == null : l.salvo != null && Math.abs(volume - l.salvo) < 1e-6;
  if (igual) delete estado.rasc[chave]; else estado.rasc[chave] = { ...l, volume };
  pintarAjuste(chave);
  atualizarBarra();
}

function atualizarBarra() {
  const barra = document.getElementById("s-barra");
  if (!barra) return;
  const itens = Object.values(estado.rasc);
  barra.classList.toggle("visivel", itens.length > 0);
  if (!itens.length) return;
  const dif = itens.reduce((s, r) => {
    const vol = r.volume == null ? r.formula : r.volume >= 0 ? r.volume : r.salvo ?? r.formula;
    return s + (vol - (r.salvo ?? r.formula)) * r.preco;
  }, 0);
  const d = estado.dados;
  const nome = (v) => d?.opcoes.vendedores.find((x) => x.id === v)?.nome || `vendedor ${v}`;
  const aprovadas = [...new Set(itens.map((r) => r.v))].filter((v) => d?.resumo.find((x) => x.id === v)?.aprovada).map(nome);
  document.getElementById("s-barra-n").textContent = `${itens.length === 1 ? "1 ajuste não salvo" : `${itens.length} ajustes não salvos`}`
    + ` · meta ${dif >= 0 ? "+" : "−"}${fmt.moeda(Math.abs(dif))}`
    + (aprovadas.length ? ` · muda a meta aprovada de ${aprovadas.join(", ")}` : "");
}

async function salvarAjustes() {
  const itens = Object.values(estado.rasc);
  if (!itens.length || !estado.rascDe) return;
  const ruim = itens.find((r) => r.volume != null && !(r.volume >= 0));
  if (ruim) { toast(`A meta de volume de ${ruim.nome} precisa ser um número a partir de zero.`, "erro"); return; }
  const [uf, mes] = estado.rascDe.split("|");
  const btn = document.getElementById("s-salvar");
  btn.disabled = true;
  try {
    const r = await api("/api/sugestao/ajustes", { json: { estado: uf, mes, itens: itens.map((x) => (
      { id_vendedor: x.v, id_area: x.a, id_produto: x.p, meta_volume: x.volume })) } });
    estado.rasc = {};
    atualizarBarra();
    toast(r.aprovadas.length ? `Ajustes gravados; a meta aprovada de ${r.aprovadas.join(", ")} mudou junto`
      : `${r.gravados === 1 ? "Ajuste gravado" : `${r.gravados} ajustes gravados`}`);
    if (ctx.aoAjustar) ctx.aoAjustar(r.aprovadas.length > 0);
    carregar(true);
  } catch (e) {
    toast(e.message, "erro");
  } finally {
    btn.disabled = false;
  }
}

// ---------- resumo dos vendedores ----------
function resumo(d, i) {
  const m = d.mes;
  const linhas = d.resumo;
  const soma = (k) => linhas.reduce((a, r) => a + (r[k] || 0), 0);
  const base = soma("base_rs"), meta = soma("meta_rs");
  const lancadas = linhas.filter((r) => r.meta_lancada != null);
  const totalLancada = lancadas.reduce((a, r) => a + r.meta_lancada, 0);
  const dif = (v) => (v == null ? "—" : `${v >= 0 ? "+" : "−"}${fmt.moeda(Math.abs(v))}`);
  const corpo = `
    <div class="relatorio-cab">
      <img src="/img/logo-maisvida.png" alt="Mais Vida">
      <div>
        <div class="rt">Sugestão de metas ${esc(d.estado)} · ${esc(m.rotulo_meta)}</div>
        <div class="rs">Base: ${esc(m.rotulo_base)} · dados até ${fmt.semana(d.data_ref)}, ${fmt.data(d.data_ref)}</div>
      </div>
    </div>
    <table class="relatorio-tabela sug-resumo">
      <thead><tr><th>Vendedor</th><th>Base (${esc(m.curto_base)})</th><th class="total">Meta sugerida</th><th>Crescimento</th>
        <th>Meta lançada</th><th>Lançada − sugerida</th></tr></thead>
      <tbody>${linhas.map((r) => `<tr data-vendedor="${r.id}" class="${escolhidos(d).includes(r.id) ? "sel" : ""}" title="Clique para ver só ${esc(r.nome)} · Ctrl+clique junta ao filtro ou tira dele">
        <td class="rotulo">${esc(r.nome)}${r.equipe === "EDIR" ? " <small>(Edir)</small>" : ""}</td>
        <td>${fmt.moeda(r.base_rs)}</td><td class="total">${fmt.moeda(r.meta_rs)}</td><td>${sinal(r.crescimento)}</td>
        <td>${r.meta_lancada != null ? fmt.moeda(r.meta_lancada) : "—"}${r.aprovada ? ` <span class="sug-aprovada" title="Aprovada no painel (Configurar › Aprovação de metas)">${icone("visto")}</span>` : ""}</td><td>${dif(r.diferenca)}</td></tr>`).join("")}</tbody>
      <tfoot><tr><td class="rotulo">Total</td><td>${fmt.moeda(base)}</td><td class="total">${fmt.moeda(meta)}</td>
        <td>${base > 0 ? sinal(meta / base - 1) : "—"}</td><td>${lancadas.length ? fmt.moeda(totalLancada) : "—"}</td>
        <td>${lancadas.length ? dif(totalLancada - lancadas.reduce((a, r) => a + r.meta_rs, 0)) : "—"}</td></tr></tfoot>
    </table>`;
  const arquivo = `sugestao-metas-${d.estado}-${m.meta}`;
  return `
  <section class="cartao secao entra" style="--i:${i}">
    <div class="cartao-cab">
      <div><h3>${icone("pessoas")}Resumo dos vendedores do ${esc(d.estado)}</h3>
        <p class="sub">Todos os vendedores do seu acesso, sem os filtros de vendedor e área · clique num vendedor para ver só ele (Ctrl+clique junta ou tira do filtro) · a meta lançada é a aprovada no painel (com ✓) ou a META FATURAMENTO da METAS.xlsx</p></div>
      <div class="acoes-relatorio">
        <button class="btn" data-captura="copiar" data-arquivo="${arquivo}" title="Copia a tabela como imagem para colar no WhatsApp">${icone("disco")}Copiar imagem</button>
        <button class="btn icone" data-captura="baixar" data-arquivo="${arquivo}" title="Baixar a tabela como imagem (PNG)">${icone("abaixo")}</button>
      </div>
    </div>
    <div class="tabela-rolagem relatorio-rolagem"><div class="relatorio">${corpo}</div></div>
  </section>`;
}

// ---------- como é calculado ----------
function comoCalcula(d, i) {
  const p = d.parametros, m = d.mes, ba = d.estado === "BA";
  return `
  <section class="cartao secao entra metodo" style="--i:${i}">
    <details>
      <summary>
        <h3>${icone("info")}Como a sugestão é calculada</h3>
        <span class="sub">A conta das páginas de sugestão do Power BI, passo a passo, com os números em vigor</span>
      </summary>
      <div class="metodo-corpo">
        <ol class="metodo-passos">
          <li><b>Carteira de hoje:</b> entram as vendas e devoluções dos clientes que estão hoje na carteira de cada vendedor,
            com o histórico inteiro deles (cliente repassado leva o histórico para o vendedor novo). No BA a área é a área atual
            do cliente. A conta é por <b>${esc(p.grao)}</b>.</li>
          <li><b>Volume do mês base (${esc(m.rotulo_base)}):</b> vendas válidas menos as devoluções que descontam (motivos e
            canceladas como nas Configurações das metas), com as equivalências de produto. Produtos "não conta" ficam fora.</li>
          <li><b>Por faturamento:</b> o volume do mês base é dividido pelos faturamentos dele (${ba
            ? "os da área: cada dia de atendimento, de Gestão › Configurar, é faturado no prazo da área, em geral o dia útil seguinte (Eunápolis fatura dois dias úteis depois); áreas quinzenais têm número fixo e qualquer área pode ser ajustada num mês em Configurar"
            : "os dias úteis do ES, com os feriados e os extras das Configurações das metas"}).</li>
          <li><b>Sazonalidade:</b> o ritmo de ${esc(p.meta_ly)} sobre o de ${esc(p.base_ly)}, por faturamento. Sem venda no ano
            passado vale 1 (sem ajuste); o teto é <b>+${fmt.pct(p.teto_sazonalidade, 0)}</b>; uma queda no ano passado reduz a meta.</li>
          <li><b>Crescimento proposto:</b> ${fmt.pct(p.crescimento, 0)} no ano menos o acumulado de ${esc(p.acumulado.de)} a
            ${esc(p.acumulado.ate)} sobre ${esc(p.acumulado.de_ly)} a ${esc(p.acumulado.ate_ly)}, entre <b>0%</b> e
            <b>+${fmt.pct(p.teto_crescimento, 0)}</b>. Quem já cresceu mais que ${fmt.pct(p.crescimento, 0)} no ano fica com 0%.</li>
          <li><b>Meta (volume):</b> por faturamento × sazonalidade × faturamentos de ${esc(m.rotulo_meta)} × crescimento proposto.</li>
          <li><b>Faixa:</b> ${p.faixa.ativa
            ? `a meta de volume fica entre um piso e um teto. As referências são a média do ritmo (volume ÷ faturamentos) de
            ${esc(p.faixa.recente.de)} a ${esc(p.faixa.recente.ate)} e a de ${esc(p.faixa.ano_passado.de)} a ${esc(p.faixa.ano_passado.ate)}
            (o ano passado em volta do mês da meta; sem venda nele, não conta), as duas × os faturamentos de ${esc(m.curto_meta)}.
            Piso = <b>${fmt.pct(1 - p.faixa.piso, 0)}</b> da menor referência; teto = <b>${fmt.pct(1 + p.faixa.teto, 0)}</b> da maior.
            Abaixo do piso a meta sobe até ele (↑ piso); acima do teto desce até ele (↓ teto); dentro, a conta fica (—).
            Decisão de 03/11/2026, pelo teste contra o realizado de ago–out/26: o erro por item caiu de 32% para 26%.`
            : "desligada em Configurar: vale a conta."}</li>
          <li><b>Meta (R$):</b> a meta em volume × o preço médio do mês base, que é o faturamento <b>bruto</b> ÷ o volume vendido
            (sem descontar devoluções). O total é a soma das linhas, e "todos os vendedores" é a soma da sugestão de cada um.</li>
          <li><b>Ajustes do administrador:</b> a meta de volume de uma linha (${ba ? "no BA, o produto dentro da área, na tabela Por área" : "no ES, o produto de um vendedor"})
            pode ser trocada na tabela; a linha fica marcada como ajustada (também na coluna Faixa) e a sugerida pela conta aparece em cinza. A meta em R$ dela é o
            volume ajustado × o preço médio, e o resto da página soma com o ajuste. Se a meta do vendedor já está aprovada
            (Configurar › Aprovação de metas), a aprovada ganha a mesma diferença no produto e em R$; os outros produtos não mudam.</li>
        </ol>
        <h4>Diferenças em relação ao Power BI</h4>
        <ul class="metodo-passos">
          <li>Preço médio pelo faturamento bruto (o Power BI usava o líquido de todas as devoluções e dos brindes).</li>
          <li>Faturamentos calculados sozinhos, em vez da planilha "Quantidades Faturamentos.xlsx", com ajuste manual.</li>
          <li>Acumulado do ano até o mês base (em janeiro o Power BI dava +20% para todos).</li>
          <li>Devoluções canceladas não descontam, como no resto do painel; metas negativas contam como zero.</li>
        </ul>
      </div>
    </details>
  </section>`;
}
