// Página Inadimplência: quanto os clientes devem em atraso (parcela a parcela, pelo que falta pagar), se está melhorando,
// quem cobrar primeiro, onde está concentrado e como os clientes pagam. A conta fica no servidor (bi/inadimplencia.py);
// aqui é a apresentação, uma aba por pergunta: Visão geral (cartões, faixas de atraso, evolução e o que entrou × o que
// foi regularizado), Lista de cobrança (por cliente, com alertas, a linha que abre as parcelas e o arquivo em Excel ou
// PDF), Vendedores (por supervisor, vendedor, cidade, área e prazo combinado) e Pagamento (como os clientes pagam). A
// tela não mostra o código do cliente nem o do título: o nome vai como no ERP e a parcela pela nota.
import { api, esc, fmt, icone, animarContadores, animarEntradas, ligarTooltips, guardar, ler, toast, irParaLogin,
  clicarOrdem, lerNiveis, ordenarPorNiveis, marcaOrdem, linhaOrdem, SENTIDOS } from "./util.js";
import { colunasEmpilhadas, linhas } from "./graficos.js";
import { multiSelecao } from "./multiselecao.js";
import { ligarTelaCheia, sairTelaCheia, reajustarTelaCheia } from "./telacheia.js";

const ABAS = {
  geral: { titulo: "Visão geral", icone: "grafico" },
  cobranca: { titulo: "Lista de cobrança", icone: "recibo" },
  vendedores: { titulo: "Vendedores", icone: "usuario" },
  pagamento: { titulo: "Pagamento", icone: "relogio" },
};
const REGIOES = ["BA", "ES", "TERC"];
const CORTES = { vendedores: "Vendedores", cidades: "Cidades", areas: "Áreas", prazos: "Prazo combinado" };
// A chave de cada tabela na resposta do servidor ("vendedores" e "supervisores" já são os filtros da página).
const DADOS_CORTE = { vendedores: "por_vendedor", cidades: "por_cidade", areas: "por_area", prazos: "por_prazo" };
const COR = { a_vencer: "var(--inad-avencer)", vencido: "var(--inad-vencido)", inadimplente: "var(--inad-inad)", ok: "var(--inad-ok)" };
const SITUACAO = {
  a_vencer: { rotulo: "A vencer", icone: "calendario" },
  vencido: { rotulo: "Vencido", icone: "relogio" },
  inadimplente: { rotulo: "Inadimplente", icone: "alerta" },
};
// Como a parcela foi paga, da melhor para a pior (a pilha do gráfico por mês de vencimento, de baixo para cima).
const PAGAMENTO = [
  { id: "ate_vencimento", nome: "Até o dia do vencimento", cor: "var(--inad-p1)" },
  { id: "ate_7", nome: "De 1 a 7 dias depois", cor: "var(--inad-p2)" },
  { id: "ate_30", nome: "De 8 a 30 dias depois", cor: "var(--inad-p3)" },
  { id: "ate_60", nome: "De 31 a 60 dias depois", cor: "var(--inad-p4)" },
  { id: "depois_60", nome: "Mais de 60 dias depois", cor: "var(--inad-p5)" },
  { id: "em_aberto", nome: "Ainda em aberto", cor: "var(--inad-p6)" },
];
const pct1 = (v) => fmt.pct(v, 1);
const pct2 = (v) => fmt.pct(v, 2);
const NF1 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const dec1 = (v) => (v == null || isNaN(v) ? "—" : NF1.format(v));  // 23,0 (uma casa sempre, para alinhar com 19,7)
const n1 = (v) => fmt.num(v, v != null && Math.abs(v - Math.round(v)) > 0.05 ? 1 : 0);
const plural = (n, um, varios) => `${n1(n)} ${Math.abs(n - 1) < 0.05 ? um : varios}`;
const dataOuTraco = (iso) => (iso ? fmt.data(iso) : "—");
// As palavras que mudam com o modo: a página conta parcelas ou, sem elas no cache, títulos (o gênero muda junto).
const PALAVRAS = {
  parcelas: { um: "parcela", varios: "parcelas", a: "a", A: "A", as: "as", das: "das", uma: "uma", nenhuma: "Nenhuma",
    vencida: "vencida", vencidas: "vencidas", paga: "paga", pagas: "pagas", emitida: "emitida", dela: "dela" },
  titulos: { um: "título", varios: "títulos", a: "o", A: "O", as: "os", das: "dos", uma: "um", nenhuma: "Nenhum",
    vencida: "vencido", vencidas: "vencidos", paga: "pago", pagas: "pagos", emitida: "emitido", dela: "dele" },
};
const pal = (d) => PALAVRAS[d?.modo] || PALAVRAS.parcelas;
// No modo por título, as colunas que falam de parcela falam de título.
const NO_TITULO = {
  inadimplente: { dica: "O que falta pagar dos títulos vencidos há mais de 7 dias" },
  parcelas: { rotulo: "Títulos", dica: "Títulos vencidos há mais de 7 dias" },
  dias: { dica: "Dias de atraso do título mais antigo" },
  meses_com_atraso: { dica: "Em quantos dos últimos 12 meses teve título que passou de 7 dias de atraso" },
  clientes: { dica: "Clientes com título vencido há mais de 7 dias" },
};
const noModo = (c, d) => (c && d?.modo === "titulos" && NO_TITULO[c.id] ? { ...c, ...NO_TITULO[c.id] } : c);

// As colunas da lista de cobrança. valor: o que ordena; tipo: texto, data ou número (padrão).
const COLUNAS = [
  { id: "nome", rotulo: "Cliente", tipo: "texto", valor: (x) => x.nome },
  { id: "vendedor", rotulo: "Vendedor", tipo: "texto", valor: (x) => x.vendedor.nome },
  { id: "inadimplente", rotulo: "Inadimplente", valor: (x) => x.inadimplente, dica: "O que falta pagar das parcelas vencidas há mais de 7 dias" },
  { id: "parcelas", rotulo: "Parcelas", valor: (x) => x.parcelas, dica: "Parcelas vencidas há mais de 7 dias" },
  { id: "dias", rotulo: "Dias", valor: (x) => x.dias, dica: "Dias de atraso da parcela mais antiga" },
  { id: "em_aberto", rotulo: "Total em aberto", valor: (x) => x.em_aberto, dica: "Tudo o que o cliente tem a pagar, vencido ou não" },
  { id: "limite", rotulo: "Limite de crédito", valor: (x) => x.limite ?? -1, dica: "O limite do cadastro e quanto dele o total em aberto ocupa" },
  { id: "bloqueado", rotulo: "Bloqueio no ERP", valor: (x) => (x.bloqueado ? 1 : 0) },
  { id: "ultima_compra", rotulo: "Última compra", tipo: "data", valor: (x) => x.ultima_compra || "" },
  { id: "ultima_quitacao", rotulo: "Último pagamento", tipo: "data", valor: (x) => x.ultima_quitacao || "" },
  { id: "meses_com_atraso", rotulo: "Meses com atraso", valor: (x) => x.meses_com_atraso, dica: "Em quantos dos últimos 12 meses teve parcela que passou de 7 dias de atraso" },
];
const coluna = (id) => COLUNAS.find((c) => c.id === id);
// As colunas das tabelas da aba Vendedores (a primeira muda de nome com o corte).
const COLUNAS_CORTE = [
  { id: "nome", rotulo: "Nome", tipo: "texto" },
  { id: "inadimplente", rotulo: "Inadimplente", f: fmt.moeda, dica: "O que falta pagar das parcelas vencidas há mais de 7 dias" },
  { id: "pct_vendas", rotulo: "% das vendas a prazo", f: pct2, dica: "Inadimplente ÷ vendas a prazo de 12 meses" },
  { id: "clientes", rotulo: "Clientes", f: (v) => fmt.num(v), dica: "Clientes com parcela vencida há mais de 7 dias" },
  { id: "parcelas", rotulo: "Parcelas", f: (v) => fmt.num(v), dica: "Parcelas vencidas há mais de 7 dias" },
  { id: "em_aberto", rotulo: "Total em aberto", f: fmt.moeda, dica: "Tudo o que há a receber, vencido ou não" },
  { id: "vendas_12m", rotulo: "Vendas a prazo em 12 meses", f: fmt.moeda, dica: "O total dos títulos emitidos nos últimos 365 dias" },
  { id: "pontualidade", rotulo: "Pontualidade", f: pct1, dica: "Do valor que venceu em 12 meses, a parte paga até 7 dias depois do vencimento" },
];
const ORDEM_PADRAO = [{ campo: "inadimplente", desc: true }];

let ctx = null;
let filtroV = null;
let esperaBusca = 0;
let ligadoUmaVez = false;
const estado = {
  aba: "geral", regiao: "", supervisor: "", vendedores: [], dados: null, pedido: 0, escala: "valor",
  alerta: "", faixa: "", busca: "", ordens: ORDEM_PADRAO, aberto: null, animar: true,
  corte: "vendedores", ordensCorte: ORDEM_PADRAO,
};

export function montarInadimplencia(container, contexto) {
  ctx = contexto;
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const salvo = ler("mv-inadimplencia", {}) || {};
  Object.assign(estado, {
    aba: ABAS[q.get("aba")] ? q.get("aba") : ABAS[salvo.aba] ? salvo.aba : "geral",
    regiao: REGIOES.includes(q.get("r")) ? q.get("r") : "",
    supervisor: /^\d+$/.test(q.get("s") || "") ? q.get("s") : "",
    vendedores: (q.get("v") || "").split(",").filter((x) => /^\d+$/.test(x)).map(Number),
    escala: salvo.escala === "pct" ? "pct" : "valor",
    ordens: lerNiveis(salvo.ordem, (c) => !!coluna(c), ORDEM_PADRAO),
    corte: CORTES[salvo.corte] ? salvo.corte : "vendedores",
    ordensCorte: lerNiveis(salvo.ordemCorte, (c) => COLUNAS_CORTE.some((x) => x.id === c), ORDEM_PADRAO),
    dados: null, alerta: "", faixa: "", busca: "", aberto: null, animar: true,
  });
  container.innerHTML = `
    <div class="controles entra" style="--i:0">
      <div class="visoes" role="tablist" aria-label="Inadimplência" id="inad-abas">
        <span class="indicador"></span>
        ${Object.entries(ABAS).map(([id, a]) => `<button class="visao" role="tab" data-aba="${id}">${icone(a.icone)}${a.titulo}</button>`).join("")}
      </div>
      <div class="filtros">
        <label class="campo" title="Região"><span class="ic-campo">${icone("mapa")}</span><select id="inad-regiao" aria-label="Região"><option value="">Todas as regiões</option></select></label>
        <label class="campo" title="Supervisor do cadastro do ERP"><span class="ic-campo">${icone("pessoas")}</span><select id="inad-supervisor" aria-label="Supervisor"><option value="">Todos os supervisores</option></select></label>
        <div id="inad-vendedores" hidden></div>
      </div>
    </div>
    <div id="inad-avisos"></div>
    <div id="inad-conteudo"><div class="grade secao">
      <div class="kpis n4 inad-kpis">${'<div class="esqueleto" style="height:170px"></div>'.repeat(4)}</div>
      <div class="esqueleto" style="height:380px"></div></div>
    </div>`;
  filtroV = multiSelecao(container.querySelector("#inad-vendedores"), {
    rotulo: "Vendedores", icone: "usuario", todos: "Todos os vendedores", plural: "vendedores", busca: "Buscar vendedor",
    itens: [], selecionados: [], nomesAte: 2,
    aoAplicar: (lista) => { estado.vendedores = lista; estado.aberto = null; carregar(); },
  });
  container.querySelectorAll("[data-aba]").forEach((b) => b.addEventListener("click", () => {
    if (estado.aba === b.dataset.aba) return;
    estado.aba = b.dataset.aba;
    marcarAba();
    carregar();
  }));
  container.querySelector("#inad-regiao").addEventListener("change", (e) => {
    Object.assign(estado, { regiao: e.target.value, supervisor: "", vendedores: [], aberto: null });
    carregar();
  });
  container.querySelector("#inad-supervisor").addEventListener("change", (e) => {
    Object.assign(estado, { supervisor: e.target.value, vendedores: [], aberto: null });
    carregar();
  });
  const conteudo = container.querySelector("#inad-conteudo");
  conteudo.addEventListener("click", aoClicar);
  conteudo.addEventListener("keydown", (e) => {
    const tr = e.target.closest?.("tr[data-cliente], tr[data-ir]");
    if (tr && e.target === tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); tr.click(); }
  });
  conteudo.addEventListener("change", (e) => {
    if (e.target.id === "inad-faixa") { estado.faixa = e.target.value; estado.aberto = null; desenharLista(); }
  });
  conteudo.addEventListener("input", (e) => {
    if (e.target.id !== "inad-busca") return;
    estado.busca = e.target.value;
    clearTimeout(esperaBusca);
    esperaBusca = setTimeout(desenharLista, 150);
  });
  if (!ligadoUmaVez) { // uma vez só, mesmo quando a página é montada de novo
    ligadoUmaVez = true;
    window.addEventListener("resize", posicionarIndicador);
  }
  marcarAba();
  carregar();
}

// Chegou uma cópia nova do banco: lê de novo sem perder os filtros nem o cliente aberto.
export function recarregarInadimplencia() { if (ctx) carregar(true); }

function marcarAba() {
  document.querySelectorAll("#inad-abas [data-aba]").forEach((b) => {
    b.classList.toggle("ativa", b.dataset.aba === estado.aba);
    b.setAttribute("aria-selected", b.dataset.aba === estado.aba);
  });
  posicionarIndicador();
}

function posicionarIndicador() {
  const ativo = document.querySelector("#inad-abas .visao.ativa");
  const ind = document.querySelector("#inad-abas .indicador");
  if (!ativo || !ind) return;
  const primeira = !ind.style.width;
  if (primeira) ind.style.transition = "none";
  ind.style.transform = `translate(${ativo.offsetLeft}px, ${ativo.offsetTop}px)`;
  ind.style.width = ativo.offsetWidth + "px";
  ind.style.height = ativo.offsetHeight + "px";
  if (primeira) { void ind.offsetWidth; ind.style.transition = ""; }
}

function lembrar() {
  guardar("mv-inadimplencia", { aba: estado.aba, escala: estado.escala, ordem: estado.ordens, corte: estado.corte,
    ordemCorte: estado.ordensCorte });
}

function atualizarUrl() {
  lembrar();
  if (!location.hash.startsWith("#/inadimplencia")) return; // trocou de página enquanto carregava
  const p = new URLSearchParams({ aba: estado.aba });
  if (estado.regiao) p.set("r", estado.regiao);
  if (estado.supervisor !== "") p.set("s", estado.supervisor);
  if (estado.vendedores.length) p.set("v", estado.vendedores.join(","));
  history.replaceState(null, "", `#/inadimplencia?${p}`);
}

async function carregar(silencioso = false) {
  const conteudo = document.getElementById("inad-conteudo");
  if (!conteudo) return;
  const pedido = ++estado.pedido;
  if (estado.dados) conteudo.classList.add("recarregando");
  if (!silencioso) sairTelaCheia();
  atualizarUrl();
  try {
    const p = new URLSearchParams({ aba: estado.aba });
    if (estado.regiao) p.set("regiao", estado.regiao);
    if (estado.supervisor !== "") p.set("supervisor", estado.supervisor);
    if (estado.vendedores.length) p.set("vendedores", estado.vendedores.join(","));
    const d = await api(`/api/inadimplencia?${p}`);
    if (pedido !== estado.pedido) return;
    estado.dados = d;
    estado.animar = !silencioso;
    preencherFiltros(d);
    ctx.subtitulo(d);
    document.getElementById("inad-avisos").innerHTML = (d.avisos || [])
      .map((a) => `<div class="aviso">${icone("alerta")}<span>${esc(a)}</span></div>`).join("");
    conteudo.innerHTML = { geral: renderGeral, cobranca: renderCobranca, vendedores: renderVendedores, pagamento: renderPagamento }[d.aba](d);
    if (d.aba === "geral") { desenharEvolucao(); desenharEntradas(); }
    if (d.aba === "cobranca") desenharLista();
    if (d.aba === "vendedores") desenharCorte();
    if (d.aba === "pagamento") { desenharVencimento(); desenharPrazos(); }
    ligarTelaCheia(conteudo);
    animarContadores(conteudo);
    animarEntradas(conteudo);
    ligarTooltips(conteudo);
  } catch (e) {
    if (pedido !== estado.pedido) return;
    if (e.status === 403 && estado.regiao) { // a região guardada não é do acesso
      Object.assign(estado, { regiao: "", supervisor: "", vendedores: [] });
      return carregar(silencioso);
    }
    if (e.status === 400 && (estado.supervisor !== "" || estado.vendedores.length)) { // supervisor ou vendedor que não vale mais
      Object.assign(estado, { supervisor: "", vendedores: [] });
      if (!silencioso) toast(e.message, "erro");
      return carregar(silencioso);
    }
    const espera = e.status === 503; // os dados ainda não chegaram do computador da empresa (não é erro)
    const msg = espera ? e.message.charAt(0).toUpperCase() + e.message.slice(1) : e.message;
    conteudo.innerHTML = `<div class="cartao secao vazio">${icone(e.status === 403 ? "cadeado" : espera ? "relogio" : "alerta")}<p>${e.status === 403 || espera ? "" : "Não foi possível carregar: "}${esc(msg)}</p></div>`;
    if (!silencioso && e.status !== 403 && !espera) toast(e.message, "erro");
  } finally {
    if (pedido === estado.pedido) conteudo.classList.remove("recarregando");
  }
}

function preencherFiltros(d) {
  const reg = document.getElementById("inad-regiao");
  reg.innerHTML = `<option value="">Todas as regiões</option>` + d.regioes
    .map((r) => `<option value="${r.id}"${r.id === d.regiao ? " selected" : ""}>${esc(r.nome)}</option>`).join("");
  reg.closest(".campo").hidden = d.regioes.length < 2;
  const sup = document.getElementById("inad-supervisor");
  sup.innerHTML = `<option value="">Todos os supervisores</option>` + d.supervisores
    .map((s) => `<option value="${s.id}"${s.id === d.supervisor ? " selected" : ""}>${esc(s.nome)}</option>`).join("");
  sup.closest(".campo").hidden = d.supervisores.length < 2 && d.supervisor == null;
  const caixa = document.getElementById("inad-vendedores");
  caixa.hidden = d.vendedores_filtro.length < 2 && !d.vendedores.length;
  filtroV.definir(d.vendedores_filtro.map((v) => ({ id: v.id, nome: v.nome, grupo: v.regiao })), d.vendedores,
    d.regiao ? null : d.regioes.map((r) => ({ id: r.id, nome: r.nome })));
  estado.vendedores = d.vendedores;
}

// ---------- o que se clica ----------
function aoClicar(e) {
  const escala = e.target.closest("[data-escala]");
  if (escala) {
    estado.escala = escala.dataset.escala;
    lembrar();
    document.querySelectorAll("[data-escala]").forEach((b) => b.classList.toggle("ativo", b.dataset.escala === estado.escala));
    desenharEvolucao();
    return;
  }
  const exportarEm = e.target.closest("[data-exportar]");
  if (exportarEm) { exportar(exportarEm.dataset.exportar, exportarEm); return; }
  const alerta = e.target.closest("[data-alerta]");
  if (alerta) {
    estado.alerta = estado.alerta === alerta.dataset.alerta ? "" : alerta.dataset.alerta;
    estado.aberto = null;
    desenharLista();
    return;
  }
  const corte = e.target.closest("[data-corte]");
  if (corte) {
    estado.corte = corte.dataset.corte;
    lembrar();
    desenharCorte();
    return;
  }
  const ordemCorte = e.target.closest("[data-ordem-corte]");
  if (ordemCorte) {
    const campo = ordemCorte.dataset.ordemCorte;
    estado.ordensCorte = clicarOrdem(estado.ordensCorte, campo, campo !== "nome");
    lembrar();
    desenharCorte();
    return;
  }
  const ordem = e.target.closest("[data-ordem]");
  if (ordem) {
    const campo = ordem.dataset.ordem;
    estado.ordens = clicarOrdem(estado.ordens, campo, coluna(campo)?.tipo !== "texto");
    lembrar();
    desenharLista();
    return;
  }
  if (e.target.closest("[data-ordem-padrao]")) {
    if (estado.dados?.aba === "vendedores") { estado.ordensCorte = ORDEM_PADRAO; lembrar(); desenharCorte(); }
    else { estado.ordens = ORDEM_PADRAO; lembrar(); desenharLista(); }
    return;
  }
  const ir = e.target.closest("tr[data-ir]");
  if (ir) { irParaCobranca(ir.dataset.ir, ir.dataset.valor); return; }
  if (e.target.closest(".inad-detalhe")) return;
  const tr = e.target.closest("tr[data-cliente]");
  if (tr) alternar(Number(tr.dataset.cliente));
}

// Da aba Vendedores para a lista de cobrança já no recorte da linha clicada.
function irParaCobranca(tipo, valor) {
  if (tipo === "vendedor") estado.vendedores = [Number(valor)];
  if (tipo === "supervisor") Object.assign(estado, { supervisor: String(valor), vendedores: [] });
  Object.assign(estado, { aba: "cobranca", alerta: "", faixa: "", aberto: null, busca: tipo === "busca" ? String(valor) : "" });
  marcarAba();
  carregar();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

// ---------- apoio ----------
function kpi({ i, cor, ic, rotulo, valor, meta, rodape = [], dica = "" }) {
  return `
  <article class="cartao kpi kpi-simples entra" style="--i:${i};--cor:${cor}"${dica ? ` title="${esc(dica)}"` : ""}>
    <div class="kpi-cab"><span class="kpi-rotulo"><span class="kpi-icone">${icone(ic)}</span>${rotulo}</span></div>
    <div class="kpi-corpo"><div>
      <div class="kpi-valor">${valor}</div>
      <div class="kpi-meta">${meta}</div>
    </div></div>
    ${rodape.length ? `<div class="kpi-rodape">${rodape.map(([a, b]) => `<div class="linha-r"><span>${a}</span><b>${b}</b></div>`).join("")}</div>` : ""}
  </article>`;
}

// Inadimplência que sobe é ruim (vermelho), que cai é bom (verde); sempre com a seta e o texto. modo "pp": a diferença
// de um % em pontos percentuais; "rel": a variação relativa.
function chip(atual, antes, rotulo, modo = "rel") {
  if (atual == null || antes == null) return "";
  const dif = atual - antes;
  const titulo = `Comparado com ${rotulo}`;
  let igual, texto;
  if (modo === "pp") {
    igual = Math.abs(dif) < 5e-5;
    texto = `${fmt.num(Math.abs(dif) * 100, 2)} p.p.`;
  } else {
    igual = antes ? Math.abs(dif / antes) < 0.005 : Math.abs(dif) < 1e-9;
    texto = antes ? fmt.pct(Math.abs(dif / antes), 0) : "novo";
  }
  if (igual) return `<span class="inad-var igual" title="${esc(titulo)}">${icone("menos")}igual</span>`;
  const sobe = dif > 0;
  return `<span class="inad-var ${sobe ? "sobe" : "cai"}" title="${esc(titulo)}">${icone(sobe ? "acima" : "abaixo")}${sobe ? "+" : "−"}${texto}</span>`;
}

function vazio(ic, texto) { return `<div class="vazio">${icone(ic)}<p>${esc(texto)}</p></div>`; }

function secao(i, ic, titulo, sub, corpo, acoes = "", id = "") {
  return `
  <section class="cartao secao entra" style="--i:${i}"${id ? ` id="${id}"` : ""}>
    <div class="cartao-cab">
      <div><h3>${icone(ic)}${titulo}</h3>${sub ? `<p class="sub">${sub}</p>` : ""}</div>${acoes}
    </div>
    ${corpo}
  </section>`;
}

const unidade = (d, n) => (d.modo === "titulos" ? (n === 1 ? "título" : "títulos") : (n === 1 ? "parcela" : "parcelas"));
const contagem = (d, n) => `${fmt.num(n)} ${unidade(d, n)}`;

// A linha de cima de cada aba: de quando é a posição e o recorte escolhido.
function seloLinha(d) {
  const partes = [`Posição de ${fmt.data(d.hoje)}, o dia da cópia do banco do ERP`];
  if (d.regiao) partes.push(d.regioes.find((r) => r.id === d.regiao)?.nome || d.regiao);
  if (d.supervisor != null) partes.push(`supervisor ${d.supervisores.find((s) => s.id === d.supervisor)?.nome || ""}`.trim());
  if (d.vendedores.length) {
    const nomes = d.vendedores.map((id) => d.vendedores_filtro.find((v) => v.id === id)?.nome).filter(Boolean);
    partes.push(nomes.length <= 3 ? nomes.join(", ") : `${nomes.length} vendedores`);
  }
  return `<div class="inad-selo-linha entra" style="--i:0"><span class="pr-selo final">${icone("calendario")}${d.modo === "titulos" ? "Por título" : "Parcela a parcela"}</span><span>${esc(partes.join(" · "))}</span></div>`;
}

function seloSituacao(s) {
  const x = SITUACAO[s] || SITUACAO.a_vencer;
  return `<span class="inad-sit ${s}">${icone(x.icone)}${x.rotulo}</span>`;
}

function legenda(itens) {
  return `<div class="legenda inad-legenda">${itens.map((x) => `<span class="item"><span class="quadro" style="--c:${x.cor}"></span>${esc(x.nome)}</span>`).join("")}</div>`;
}

// ---------- Visão geral ----------
function renderGeral(d) {
  const h = d.cartoes.hoje, a = d.cartoes.anterior, m = d.cartoes.media, w = pal(d);
  const mesAnt = d.evolucao.length ? d.evolucao[d.evolucao.length - 1].mes.curto : "";
  const rotA = `o fim de ${mesAnt}`, rotM = `a média dos ${m.meses} fins de mês anteriores`;
  const curtoA = `Fim de ${mesAnt}`, curtoM = `Média de ${m.meses} meses`;
  const rodape = (valorA, valorM, atual, campo, modo, f) => [
    ...(a ? [[curtoA, `${f(valorA)} ${chip(atual, a[campo], rotA, modo)}`]] : []),
    ...(m.meses ? [[curtoM, `${f(valorM)} ${chip(atual, m[campo], rotM, modo)}`]] : []),
  ];
  const cartoes = [
    kpi({
      i: 1, cor: COR.inadimplente, ic: "alerta", rotulo: "Valor inadimplente", valor: fmt.moeda(h.inadimplente),
      dica: `O que falta pagar ${w.das} ${w.varios} em aberto ${w.vencidas} há mais de ${d.tolerancia} dias`,
      meta: `<b>${contagem(d, h.parcelas)}</b> de ${plural(h.clientes, "cliente", "clientes")}, ${h.parcelas === 1 ? w.vencida : w.vencidas} há mais de ${d.tolerancia} dias`,
      rodape: rodape(a?.inadimplente, m.inadimplente, h.inadimplente, "inadimplente", "rel", fmt.moeda),
    }),
    kpi({
      i: 2, cor: "var(--acento)", ic: "moeda", rotulo: "% das vendas a prazo", valor: pct2(h.pct_vendas),
      dica: "Valor inadimplente ÷ total dos títulos emitidos nos últimos 365 dias",
      meta: `de <b>${fmt.moedaC(h.vendas_12m)}</b> vendidos a prazo em 12 meses`,
      rodape: rodape(a?.pct_vendas, m.pct_vendas, h.pct_vendas, "pct_vendas", "pp", pct2),
    }),
    kpi({
      i: 3, cor: "var(--s-fat)", ic: "recibo", rotulo: "% do que está em aberto", valor: pct1(h.pct_aberto),
      dica: "Valor inadimplente ÷ tudo o que há a receber, vencido ou não",
      meta: `de <b>${fmt.moedaC(h.em_aberto)}</b> a receber`,
      rodape: rodape(a?.pct_aberto, m.pct_aberto, h.pct_aberto, "pct_aberto", "pp", pct1),
    }),
    kpi({
      i: 4, cor: "var(--k-cli)", ic: "pessoas", rotulo: "Clientes inadimplentes", valor: fmt.num(h.clientes),
      dica: `Clientes com pelo menos ${w.uma} ${w.um} ${w.vencida} há mais de ${d.tolerancia} dias`,
      meta: `devem em média <b>${fmt.moeda(h.clientes ? h.inadimplente / h.clientes : 0)}</b> cada um`,
      rodape: rodape(a?.clientes, m.clientes, h.clientes, "clientes", "rel", n1),
    }),
  ].join("");
  const total = d.composicao.reduce((s, x) => s + x.valor, 0);
  const composicao = secao(5, "recibo", "O que está em aberto",
    `${fmt.moeda(total)} a receber, pelo vencimento de cada ${unidade(d, 1)}`,
    total > 0.005 ? `
    <div class="inad-comp" role="img" aria-label="${esc(d.composicao.map((x) => `${x.nome}: ${fmt.moeda(x.valor)}`).join("; "))}">
      ${d.composicao.map((x) => `<span style="--c:${COR[x.id]}" data-largura="${(x.valor / total) * 100}%"></span>`).join("")}
    </div>
    <div class="inad-comp-leg">${d.composicao.map((x) => `
      <div><span class="inad-ponto" style="--c:${COR[x.id]}"></span><div><b>${esc(x.nome)}</b>
        <span class="inad-num">${fmt.moeda(x.valor)}</span>
        <small>${pct1(x.valor / total)} · ${contagem(d, x.parcelas)} · ${plural(x.clientes, "cliente", "clientes")}</small></div></div>`).join("")}
    </div>
    <p class="inad-nota">${icone("info")}<span>Vencido de 1 a ${d.tolerancia} dias ainda está na tolerância: a maior parte é paga nesses dias e não conta como inadimplência.</span></p>`
      : vazio("recibo", "Nada em aberto neste recorte."));
  const max = Math.max(1, ...d.faixas.map((f) => f.valor));
  const antigo = d.muito_antigo;
  const faixas = secao(6, "ranking", "Faixas de atraso", `O valor inadimplente pelos dias de atraso de cada ${unidade(d, 1)}`,
    h.inadimplente > 0.005 ? `
    <div class="barras inad-faixas">${d.faixas.map((f) => `
      <div class="barra-l">
        <span class="nome">${esc(f.nome)}</span>
        <span class="trilho"><span class="enche" style="--cor:${COR.inadimplente}" data-largura="${(f.valor / max) * 100}%"></span></span>
        <span class="val">${fmt.moeda(f.valor)}<small>${pct1(f.pct)} · ${contagem(d, f.parcelas)} · ${plural(f.clientes, "cliente", "clientes")}</small></span>
      </div>`).join("")}
    </div>
    ${antigo.valor > 0.005 ? `<p class="inad-nota">${icone("info")}<span>Dos mais de 180 dias, <b>${fmt.moeda(antigo.valor)}</b> (${contagem(d, antigo.parcelas)} de ${plural(antigo.clientes, "cliente", "clientes")}) estão vencidos há mais de 1 ano.</span></p>` : ""}`
      : vazio("certo", `${w.nenhuma} ${w.um} ${w.vencida} há mais de ${d.tolerancia} dias neste recorte.`));
  const evolucao = secao(7, "grafico", "Evolução em 24 meses",
    `<span id="inad-evo-sub"></span>`, `<div class="grafico inad-grafico" id="inad-evolucao"></div>`,
    `<div class="seg-mini" role="group" aria-label="Escala do gráfico">
      <button type="button" data-escala="valor" class="${estado.escala === "valor" ? "ativo" : ""}">R$</button>
      <button type="button" data-escala="pct" class="${estado.escala === "pct" ? "ativo" : ""}">% das vendas a prazo</button>
    </div>`);
  const entradas = secao(8, "tendencia", "Entrou × foi regularizado",
    `Em cada mês, o valor ${w.das} ${w.varios} que completaram ${d.tolerancia + 1} dias de atraso: quanto já foi pago e quanto segue em aberto hoje`,
    `${legenda([{ nome: "Já foi pago", cor: COR.ok }, { nome: "Segue em aberto", cor: COR.inadimplente }])}<div class="grafico inad-grafico" id="inad-entradas"></div>`);
  return `${seloLinha(d)}<section class="kpis n4 secao inad-kpis">${cartoes}</section>
    <div class="duas-colunas iguais secao inad-duas">${composicao}${faixas}</div>${evolucao}${entradas}${metodo(d, 9)}`;
}

function desenharEvolucao() {
  const el = document.getElementById("inad-evolucao");
  const d = estado.dados;
  if (!el || !d || d.aba !== "geral") return;
  const pct = estado.escala === "pct";
  const sub = document.getElementById("inad-evo-sub");
  if (sub) sub.textContent = pct ? "O valor inadimplente no fim de cada mês, em % das vendas a prazo dos 12 meses até ele" : "O valor inadimplente no fim de cada mês, em R$";
  const pontos = [...d.evolucao.map((x) => ({ ...x, rotulo: x.mes.curto })), { ...d.cartoes.hoje, rotulo: "hoje" }];
  colunasEmpilhadas(el, {
    meses: pontos.map((x) => x.rotulo),
    series: [{ id: "v", nome: "Inadimplente", cor: COR.inadimplente }],
    valores: pontos.map((x) => ({ v: pct ? (x.pct_vendas || 0) : x.inadimplente })),
    formato: pct ? pct2 : fmt.moeda,
    eixo: pct ? (v) => fmt.pct(v, v === 0 ? 0 : 2) : fmt.eixo,
    destaque: pontos.length - 1,
    total: false,
    rotulo: "Valor inadimplente no fim de cada mês",
    vazio: "Nenhuma inadimplência nestes meses.",
    extra: (i) => {
      const x = pontos[i];
      return `<div class="tt-l"><span>${pct ? "Em R$" : "% das vendas a prazo"}</span><b>${pct ? fmt.moeda(x.inadimplente) : pct2(x.pct_vendas)}</b></div>`
        + `<div class="tt-l"><span>Clientes</span><b>${fmt.num(x.clientes)}</b></div>`
        + `<div class="tt-l"><span>${d.modo === "titulos" ? "Títulos" : "Parcelas"}</span><b>${fmt.num(x.parcelas)}</b></div>`
        + `<div class="tt-l"><span>Total em aberto</span><b>${fmt.moedaC(x.em_aberto)}</b></div>`
        + `<div class="tt-l"><span>Vendas a prazo em 12 meses</span><b>${fmt.moedaC(x.vendas_12m)}</b></div>`
        + (i === pontos.length - 1 ? `<div class="tt-d">Posição de ${fmt.data(d.hoje)}</div>` : "");
    },
  });
}

function desenharEntradas() {
  const el = document.getElementById("inad-entradas");
  const d = estado.dados;
  if (!el || !d || d.aba !== "geral") return;
  colunasEmpilhadas(el, {
    meses: d.entradas.map((x) => x.mes.curto),
    series: [{ id: "regularizado", nome: "Já foi pago", cor: COR.ok }, { id: "segue", nome: "Segue em aberto", cor: COR.inadimplente }],
    valores: d.entradas.map((x) => ({ regularizado: x.regularizado, segue: x.segue })),
    formato: fmt.moeda,
    destaque: d.entradas.length - 1,
    rotulo: "Valor que entrou na inadimplência em cada mês: o que já foi pago e o que segue em aberto",
    vazio: `${pal(d).nenhuma} ${pal(d).um} passou de ${d.tolerancia} dias de atraso nestes meses.`,
    extra: (i) => {
      const x = d.entradas[i];
      return `<div class="tt-l"><span>Já pago</span><b>${x.entrou ? fmt.pct(x.regularizado / x.entrou, 0) : "—"} do que entrou</b></div>`
        + `<div class="tt-l"><span>${d.modo === "titulos" ? "Títulos" : "Parcelas"}</span><b>${fmt.num(x.parcelas)} de ${plural(x.clientes, "cliente", "clientes")}</b></div>`
        + (x.parcial ? `<div class="tt-d">Mês em andamento</div>` : "");
    },
  });
}

// ---------- Lista de cobrança ----------
function renderCobranca(d) {
  const t = d.total, c = d.concentracao, w = pal(d);
  const valores = d.itens.map((x) => x.inadimplente).sort((a, b) => a - b);
  const mediana = valores.length ? (valores[Math.floor((valores.length - 1) / 2)] + valores[Math.ceil((valores.length - 1) / 2)]) / 2 : null;
  const vendeu = d.alertas.find((a) => a.id === "vendeu");
  const cartoes = [
    kpi({
      i: 1, cor: COR.inadimplente, ic: "alerta", rotulo: "Na lista", valor: fmt.moeda(t.inadimplente),
      meta: `<b>${plural(t.clientes, "cliente", "clientes")}</b> com ${contagem(d, t.parcelas)} ${t.parcelas === 1 ? w.vencida : w.vencidas} há mais de ${d.tolerancia} dias`,
      rodape: [["Total em aberto desses clientes", fmt.moeda(t.em_aberto)]],
    }),
    kpi({
      i: 2, cor: "var(--s-fat)", ic: "ranking", rotulo: "Nos 10 maiores", valor: c.top10 == null ? "—" : fmt.pct(c.top10, 0),
      dica: "Quanto do valor inadimplente está nos clientes que mais devem",
      meta: "do valor inadimplente está nos 10 clientes que mais devem",
      rodape: [["Nos 20 maiores", c.top20 == null ? "—" : fmt.pct(c.top20, 0)], ["Metade dos clientes deve até", fmt.moeda(mediana)]],
    }),
    vendeu ? kpi({
      i: 3, cor: "var(--acento)", ic: "moeda", rotulo: "Vendido a quem já devia", valor: fmt.moedaC(vendeu.vendas.valor),
      dica: vendeu.descricao,
      meta: `em ${plural(vendeu.vendas.titulos, "venda a prazo", "vendas a prazo")} dos últimos ${vendeu.vendas.dias} dias, para ${plural(vendeu.vendas.clientes, "cliente que já tinha", "clientes que já tinham")} ${w.um} ${w.vencida} há mais de ${d.tolerancia} dias`,
      rodape: [["Seguem inadimplentes hoje", plural(vendeu.clientes, "cliente", "clientes")]],
    }) : "",
  ].join("");
  return `${seloLinha(d)}<section class="kpis n3 secao inad-kpis">${cartoes}</section>
    <section class="cartao secao entra inad-lista" style="--i:4" id="inad-lista"></section>${metodo(d, 5)}`;
}

const colunasDaLista = (d) => COLUNAS.filter((c) => c.id !== "bloqueado" || d.itens.some((x) => x.bloqueado != null) || !d.itens.length);

function visiveis(d) {
  const termo = estado.busca.trim().toLowerCase();
  const itens = d.itens.filter((x) => (!estado.alerta || x.alertas.includes(estado.alerta)) && (!estado.faixa || x.faixa === estado.faixa)
    && (!termo || [x.nome, x.cidade, x.uf, x.area, x.vendedor.nome, x.supervisor, x.id].join(" ").toLowerCase().includes(termo)));
  return ordenarPorNiveis(itens, estado.ordens, (campo, a, b) => {
    const col = coluna(campo);
    if (!col) return 0;
    const va = col.valor(a), vb = col.valor(b);
    return typeof va === "string" ? va.localeCompare(vb, "pt-BR") : va - vb;
  }, (a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
}

function desenharLista() {
  const d = estado.dados, el = document.getElementById("inad-lista");
  if (!d || d.aba !== "cobranca" || !el) return;
  const lista = visiveis(d), cols = colunasDaLista(d);
  if (estado.aberto != null && !lista.some((x) => x.id === estado.aberto)) estado.aberto = null;
  const rolagem = el.querySelector(".tabela-rolagem");
  const pos = rolagem ? [rolagem.scrollTop, rolagem.scrollLeft] : null;
  const foco = document.activeElement?.id === "inad-busca" ? [document.activeElement.selectionStart, document.activeElement.selectionEnd] : null;
  const chips = [{ id: "", nome: "Todos", clientes: d.itens.length, descricao: "Todos os clientes da lista" }, ...d.alertas]
    .map((a) => `<button type="button" class="mj-chip${estado.alerta === a.id ? " ativo" : ""}${a.clientes ? "" : " zero"}" data-alerta="${a.id}" title="${esc(a.descricao)}">${esc(a.nome)}<b>${fmt.num(a.clientes)}</b></button>`).join("");
  const th = (c0) => {
    const c = noModo(c0, d), m = marcaOrdem(estado.ordens, c.id);
    return `<th class="${c.tipo === "texto" ? "esq" : ""}"${m.aria}${c.dica ? ` title="${esc(c.dica)}"` : ""}>
      <button type="button" class="crm-ordem${m.classe}" data-ordem="${c.id}">${esc(c.rotulo)}<span class="crm-seta-o" aria-hidden="true">${m.seta}</span></button></th>`;
  };
  let tabela;
  if (!d.itens.length) tabela = vazio("certo", `Nenhum cliente com ${pal(d).um} ${pal(d).vencida} há mais de ${d.tolerancia} dias neste recorte.`);
  else if (!lista.length) tabela = vazio("busca", "Nenhum cliente com estes filtros.");
  else {
    tabela = `${linhaOrdem(estado.ordens, ORDEM_PADRAO, (id) => { const c = noModo(coluna(id), d); return c && { rotulo: c.rotulo, tipo: c.tipo || "numero" }; })}
      <div class="tabela-rolagem inad-rolagem"><table class="dados inad-tabela${estado.animar ? " inad-entra" : ""}">
      <thead><tr>${cols.map(th).join("")}</tr></thead>
      <tbody>${lista.map((x, i) => linha(d, x, i, cols)).join("")}</tbody></table></div>`;
  }
  const soma = lista.reduce((s, x) => s + x.inadimplente, 0);
  const quantos = lista.length === d.itens.length ? plural(lista.length, "cliente", "clientes") : `${fmt.num(lista.length)} de ${plural(d.itens.length, "cliente", "clientes")}`;
  el.innerHTML = `
    <div class="cartao-cab inad-lista-cab">
      <div><h3>${icone("recibo")}Quem cobrar</h3>
        <p class="sub">${quantos} · ${fmt.moeda(soma)} inadimplentes · clique no cliente para ver ${pal(d).as} ${unidade(d, 2)}</p></div>
      <div class="acoes-relatorio mj-exportar">
        <button type="button" class="btn" data-exportar="excel" title="A tabela como está na tela, em Excel">${icone("arquivo")}Excel</button>
        <button type="button" class="btn" data-exportar="pdf" title="A tabela como está na tela, em PDF">${icone("arquivo")}PDF</button>
      </div>
    </div>
    <div class="inad-filtros">
      <div class="mj-chips">${chips}</div>
      <label class="campo" title="Faixa de atraso da parcela mais antiga"><span class="ic-campo">${icone("funil")}</span><select id="inad-faixa" aria-label="Faixa de atraso">
        <option value="">Todas as faixas</option>${d.faixas.map((f) => `<option value="${f.id}"${f.id === estado.faixa ? " selected" : ""}>${esc(f.nome)}</option>`).join("")}</select></label>
      <label class="campo sem-seta inad-busca"><span class="ic-campo">${icone("busca")}</span>
        <input type="search" id="inad-busca" placeholder="Buscar cliente, cidade ou vendedor" autocomplete="off" spellcheck="false" value="${esc(estado.busca)}" aria-label="Buscar pelo nome do cliente, pela cidade ou pelo vendedor"></label>
    </div>${tabela}`;
  estado.animar = false;
  const nova = el.querySelector(".tabela-rolagem");
  if (nova && pos) { nova.scrollTop = pos[0]; nova.scrollLeft = pos[1]; }
  if (nova) nova.style.setProperty("--inad-w", `${Math.max(280, nova.clientWidth - 26)}px`);
  if (foco) { const b = document.getElementById("inad-busca"); b.focus({ preventScroll: true }); b.setSelectionRange(foco[0], foco[1]); }
  ligarTelaCheia(el);
  reajustarTelaCheia();
}

function etiquetas(d, x) {
  return x.alertas.map((k) => {
    const a = d.alertas.find((y) => y.id === k);
    return a ? `<span class="inad-tag" title="${esc(a.descricao)}">${esc(a.nome)}</span>` : "";
  }).join("");
}

function linha(d, x, i, cols) {
  const aberto = x.id === estado.aberto;
  const local = [x.cidade, x.uf].filter(Boolean).join("/");
  const celulas = {
    nome: `<td class="esq"><b>${esc(x.nome)}</b>${local ? `<small>${esc(local)}</small>` : ""}${x.alertas.length ? `<div class="inad-tags">${etiquetas(d, x)}</div>` : ""}</td>`,
    vendedor: `<td class="esq">${esc(x.vendedor.nome)}<small>${esc(x.supervisor)}${x.vendido_por_outro ? " · vendido por outro vendedor" : ""}</small></td>`,
    inadimplente: `<td><b>${fmt.moeda(x.inadimplente)}</b></td>`,
    parcelas: `<td>${fmt.num(x.parcelas)}</td>`,
    dias: `<td><span class="inad-dias${x.dias > 180 ? " antigo" : x.dias > 30 ? " medio" : ""}">${fmt.num(x.dias)}</span></td>`,
    em_aberto: `<td>${fmt.moeda(x.em_aberto)}</td>`,
    limite: `<td>${x.limite == null ? "—" : `${fmt.moeda(x.limite)}<small class="${x.pct_limite > 1 ? "inad-ruim" : ""}">${fmt.pct(x.pct_limite, 0)} em uso</small>`}</td>`,
    bloqueado: `<td>${x.bloqueado ? `<span class="inad-sit bloqueado" title="${x.bloqueado_em ? `Bloqueado no ERP em ${fmt.data(x.bloqueado_em)}` : "Bloqueado no ERP"}">${icone("cadeado")}Bloqueado</span>` : x.bloqueado == null ? "—" : `<span class="inad-fraco">sem bloqueio</span>`}</td>`,
    ultima_compra: `<td>${dataOuTraco(x.ultima_compra)}</td>`,
    ultima_quitacao: `<td>${dataOuTraco(x.ultima_quitacao)}</td>`,
    meses_com_atraso: `<td>${fmt.num(x.meses_com_atraso)}<small>de 12</small></td>`,
  };
  return `<tr class="inad-linha${aberto ? " inad-aberta" : ""}" data-cliente="${x.id}" tabindex="0" aria-expanded="${aberto}" style="--i:${Math.min(i, 20)}">
    ${cols.map((c) => celulas[c.id]).join("")}</tr>${aberto ? linhaDetalhe(d, x, cols.length) : ""}`;
}

const linhaDetalhe = (d, x, n) => `<tr class="inad-detalhe"><td colspan="${n}"><div class="inad-det-caixa">${detalhe(d, x)}</div></td></tr>`;

function detalhe(d, x) {
  const rotulo = (a) => (a.nota ? `Nota ${esc(a.nota)}${a.de > 1 ? ` · parcela ${fmt.num(a.numero)} de ${fmt.num(a.de)}` : ""}` : "Título");
  const linhasP = x.abertas.map((a) => `<tr>
      <td class="esq">${rotulo(a)}</td>
      <td>${fmt.data(a.emissao)}</td>
      <td>${fmt.data(a.vencimento)}${a.vencimento_anterior ? `<small>vencimento alterado (era ${fmt.dataCurta(a.vencimento_anterior)})</small>` : ""}</td>
      <td>${a.dias > 0 ? fmt.num(a.dias) : "—"}</td>
      <td class="esq">${seloSituacao(a.situacao)}</td>
      <td>${fmt.moeda2(a.valor)}</td>
      <td><b>${fmt.moeda2(a.saldo)}</b>${a.saldo < a.valor - 0.005 ? `<small>uma parte já foi paga</small>` : ""}</td>
      ${d.modo === "parcelas" ? `<td class="esq">${esc(a.prazo || "—")}</td>` : ""}</tr>`).join("");
  const porque = x.alertas.map((k) => {
    const a = d.alertas.find((y) => y.id === k);
    if (!a) return "";
    const texto = k === "vendeu" && x.vendeu
      ? `Recebeu ${plural(x.vendeu.titulos, "venda a prazo", "vendas a prazo")} (${fmt.moeda(x.vendeu.valor)}) nos últimos ${a.vendas.dias} dias, a última em ${fmt.data(x.vendeu.ultima)}, quando já tinha ${pal(d).um} ${pal(d).vencida} há mais de ${d.tolerancia} dias.`
      : a.descricao;
    return `<li><b>${esc(a.nome)}:</b> ${esc(texto)}</li>`;
  }).join("");
  return `
    <div class="inad-det">
      <table class="dados inad-mini">
        <thead><tr><th class="esq">${d.modo === "parcelas" ? "Parcela" : "Título"}</th><th>Emissão</th><th>Vencimento</th><th>Dias de atraso</th><th class="esq">Situação</th>
          <th>Valor</th><th>Falta pagar</th>${d.modo === "parcelas" ? `<th class="esq">Prazo combinado</th>` : ""}</tr></thead>
        <tbody>${linhasP}</tbody>
      </table>
      <p class="inad-fraco">${x.area ? `Área ${esc(x.area)} · ` : ""}${fmt.num(x.atrasos_12m)} ${d.modo === "titulos" ? (x.atrasos_12m === 1 ? "título passou" : "títulos passaram") : (x.atrasos_12m === 1 ? "parcela passou" : "parcelas passaram")} de ${d.tolerancia} dias de atraso nos últimos 12 meses${x.bloqueado && x.bloqueado_em ? ` · bloqueado no ERP em ${fmt.data(x.bloqueado_em)}` : ""}</p>
      ${porque ? `<ul class="inad-porque">${porque}</ul>` : ""}
    </div>`;
}

// Abre as parcelas do cliente (ou fecha, se já era ele) mexendo só nas linhas dele: a tabela não é refeita.
function alternar(id) {
  const d = estado.dados, tbody = document.querySelector("#inad-lista table.inad-tabela > tbody");
  if (!d || !tbody) return;
  tbody.parentElement.classList.remove("inad-entra");
  tbody.querySelectorAll(":scope > tr.inad-aberta").forEach((tr) => { tr.classList.remove("inad-aberta"); tr.setAttribute("aria-expanded", "false"); });
  tbody.querySelectorAll(":scope > tr.inad-detalhe").forEach((tr) => tr.remove());
  const tr = tbody.querySelector(`:scope > tr[data-cliente="${id}"]`);
  const x = estado.aberto === id ? null : d.itens.find((y) => y.id === id);
  estado.aberto = x && tr ? id : null;
  if (estado.aberto != null) {
    tr.classList.add("inad-aberta");
    tr.setAttribute("aria-expanded", "true");
    tr.insertAdjacentHTML("afterend", linhaDetalhe(d, x, colunasDaLista(d).length));
  }
  reajustarTelaCheia();
  tr?.focus({ preventScroll: true });
}

// Os filtros da tela por extenso, para o cabeçalho do arquivo (vazio = a lista inteira, na ordem padrão).
function textoFiltros(d) {
  const partes = [];
  if (d.regiao) partes.push(`Região: ${d.regioes.find((r) => r.id === d.regiao)?.nome || d.regiao}`);
  if (d.supervisor != null) partes.push(`Supervisor: ${d.supervisores.find((s) => s.id === d.supervisor)?.nome || ""}`);
  if (d.vendedores.length) partes.push(`Vendedores: ${d.vendedores.map((id) => d.vendedores_filtro.find((v) => v.id === id)?.nome).filter(Boolean).join(", ")}`);
  if (estado.alerta) partes.push(`Alerta: ${d.alertas.find((a) => a.id === estado.alerta)?.nome || ""}`);
  if (estado.faixa) partes.push(`Atraso: ${d.faixas.find((f) => f.id === estado.faixa)?.nome || ""}`);
  if (estado.busca.trim()) partes.push(`Busca: “${estado.busca.trim()}”`);
  const ordem = estado.ordens.map((n) => {
    const c = noModo(coluna(n.campo), d);
    if (!c) return null;
    const s = SENTIDOS[c.tipo] || SENTIDOS.numero;
    return `${c.rotulo} (${s[n.desc ? 1 : 0]})`;
  }).filter(Boolean);
  if (ordem.length) partes.push(`Ordem: ${ordem.join(" › ")}`);
  return partes.join(" · ");
}

// Pede ao servidor o Excel ou o PDF das linhas que aparecem agora, na ordem da tela, e baixa.
async function exportar(formato, botao) {
  const d = estado.dados;
  if (!d || d.aba !== "cobranca") return;
  const itens = visiveis(d);
  if (!itens.length) { toast("Nenhum cliente na tabela para baixar.", "erro"); return; }
  const nome = formato === "pdf" ? "PDF" : "Excel";
  botao.disabled = true;
  botao.classList.add("girando");
  toast(`Montando o ${nome}…`);
  try {
    const r = await fetch("/api/inadimplencia/exportar", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ formato, itens: itens.map((x) => x.id), filtros: textoFiltros(d), regiao: d.regiao || "",
        supervisor: d.supervisor ?? "", vendedores: d.vendedores }),
    });
    if (r.status === 401) { irParaLogin(); return; }
    if (!r.ok) {
      let msg = `erro ${r.status}`;
      try { msg = (await r.json()).erro || msg; } catch { /* sem corpo */ }
      throw new Error(msg);
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await r.blob());
    link.download = nomeDoArquivo(r.headers.get("Content-Disposition")) || `Inadimplência - Lista de cobrança.${formato === "pdf" ? "pdf" : "xlsx"}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    toast("Arquivo salvo em Downloads.");
  } catch (err) {
    toast(`Não foi possível baixar o ${nome}: ${err.message}`, "erro");
  } finally {
    botao.classList.remove("girando"); // a tabela pode ter sido desenhada de novo enquanto o arquivo vinha
    botao.disabled = false;
  }
}

function nomeDoArquivo(cabecalho) {
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(cabecalho || "");
  if (utf8) { try { return decodeURIComponent(utf8[1]); } catch { /* usa o outro */ } }
  return /filename="([^"]+)"/i.exec(cabecalho || "")?.[1];
}

// ---------- Vendedores ----------
function renderVendedores(d) {
  const sup = d.por_supervisor;
  return `${seloLinha(d)}
    ${secao(1, "pessoas", "Por supervisor", "Pelo supervisor do vendedor que tem o cliente na carteira hoje · clique numa linha para ver os clientes na lista de cobrança",
      tabelaCorte(d, sup, { primeira: "Supervisor", ir: "supervisor", ordens: ORDEM_PADRAO, cabecalhoFixo: true }))}
    <section class="cartao secao entra" style="--i:2" id="inad-corte"></section>${metodo(d, 3)}`;
}

function ordenarCorte(linhasC, ordens, corte) {
  return ordenarPorNiveis(linhasC, ordens, (campo, a, b) => {
    if (campo === "nome") {
      if (corte === "prazos") return (a.dias ?? 1e9) - (b.dias ?? 1e9) || String(a.nome).localeCompare(String(b.nome), "pt-BR");
      return String(a.nome).localeCompare(String(b.nome), "pt-BR");
    }
    return (a[campo] ?? -Infinity) - (b[campo] ?? -Infinity);
  }, (a, b) => String(a.nome).localeCompare(String(b.nome), "pt-BR"));
}

// Uma tabela da aba Vendedores. ir: para onde a linha leva na lista de cobrança (vendedor, supervisor ou busca);
// cabecalhoFixo: sem ordenar pelo clique (a dos supervisores, que é curta).
function tabelaCorte(d, linhasC, { primeira, ir = null, ordens, cabecalhoFixo = false, corte = null }) {
  if (!linhasC.length) return vazio("usuario", "Nada para mostrar neste recorte.");
  const mostradas = ordenarCorte(linhasC, ordens, corte);
  const max = Math.max(1, ...linhasC.map((x) => x.inadimplente));
  const th = (c0) => {
    const c = noModo(c0, d), rot = c.id === "nome" ? primeira : c.rotulo;
    if (cabecalhoFixo) return `<th class="${c.tipo === "texto" ? "esq" : ""}"${c.dica ? ` title="${esc(c.dica)}"` : ""}>${esc(rot)}</th>`;
    const m = marcaOrdem(ordens, c.id);
    return `<th class="${c.tipo === "texto" ? "esq" : ""}"${m.aria}${c.dica ? ` title="${esc(c.dica)}"` : ""}>
      <button type="button" class="crm-ordem${m.classe}" data-ordem-corte="${c.id}">${esc(rot)}<span class="crm-seta-o" aria-hidden="true">${m.seta}</span></button></th>`;
  };
  const cel = (c, x) => {
    if (c.id === "nome") {
      const sub = x.supervisor ? `<small>${esc(x.supervisor)}${d.regiao ? "" : ` · ${esc(d.regioes.find((r) => r.id === x.regiao)?.nome || x.regiao || "")}`}</small>` : "";
      return `<td class="esq"><b>${esc(x.nome)}</b>${sub}</td>`;
    }
    if (c.id === "inadimplente") return `<td class="inad-barra" style="--p:${(x.inadimplente / max) * 100}%"><b>${fmt.moeda(x.inadimplente)}</b></td>`;
    return `<td>${x[c.id] == null ? "—" : c.f(x[c.id])}</td>`;
  };
  const alvo = (x) => {
    if (!ir || x.inadimplente <= 0.005) return "";
    const valor = ir === "busca" ? String(x.nome).split("/")[0] : x.id;
    return ` data-ir="${ir}" data-valor="${esc(valor)}" tabindex="0" title="Ver os clientes na lista de cobrança"`;
  };
  const t = d.total;
  return `<div class="tabela-rolagem"><table class="dados inad-cortes">
    <thead><tr>${COLUNAS_CORTE.map(th).join("")}</tr></thead>
    <tbody>${mostradas.map((x, i) => `<tr style="--i:${Math.min(i, 20)}" class="${x.inadimplente > 0.005 ? "" : "inad-zero"}"${alvo(x)}>${COLUNAS_CORTE.map((c) => cel(c, x)).join("")}</tr>`).join("")}</tbody>
    <tfoot><tr><td class="esq">Total</td>${COLUNAS_CORTE.slice(1).map((c) => `<td>${t[c.id] == null ? "—" : c.f(t[c.id])}</td>`).join("")}</tr></tfoot>
  </table></div>`;
}

function desenharCorte() {
  const d = estado.dados, el = document.getElementById("inad-corte");
  if (!d || d.aba !== "vendedores" || !el) return;
  const cortes = Object.entries(CORTES).filter(([id]) => d[DADOS_CORTE[id]] != null);
  if (!cortes.some(([id]) => id === estado.corte)) estado.corte = "vendedores";
  const corte = estado.corte, linhasC = d[DADOS_CORTE[corte]];
  const info = {
    vendedores: { primeira: "Vendedor", ir: "vendedor", sub: "Pelo vendedor que tem o cliente na carteira hoje · clique numa linha para ver os clientes" },
    cidades: { primeira: "Cidade", ir: "busca", sub: "Pela cidade do cadastro do cliente · clique numa linha para ver os clientes" },
    areas: { primeira: "Área", ir: "busca", sub: "Pela área (rota) do cadastro do cliente · clique numa linha para ver os clientes" },
    prazos: { primeira: "Prazo combinado", ir: null, sub: "Pelo prazo combinado em cada venda (o do título) · o nome ordena do prazo mais curto ao mais longo" },
  }[corte];
  const linhaO = linhaOrdem(estado.ordensCorte, ORDEM_PADRAO, (id) => {
    const c = noModo(COLUNAS_CORTE.find((x) => x.id === id), d);
    return c && { rotulo: id === "nome" ? info.primeira : c.rotulo, tipo: c.tipo || "numero",
      ...(id === "nome" && corte === "prazos" ? { sentidos: ["mais curto primeiro", "mais longo primeiro"] } : {}) };
  });
  el.innerHTML = `
    <div class="cartao-cab">
      <div><h3>${icone("ranking")}${esc(CORTES[corte])}</h3><p class="sub">${esc(info.sub)} · ${fmt.num(linhasC.length)} ${linhasC.length === 1 ? "linha" : "linhas"}</p></div>
      <div class="seg-mini" role="group" aria-label="Como dividir">
        ${cortes.map(([id, nome]) => `<button type="button" data-corte="${id}" class="${id === corte ? "ativo" : ""}">${esc(nome)}</button>`).join("")}
      </div>
    </div>
    ${linhaO}
    ${tabelaCorte(d, linhasC, { primeira: info.primeira, ir: info.ir, ordens: estado.ordensCorte, corte })}`;
  ligarTelaCheia(el);
  reajustarTelaCheia();
}

// ---------- Pagamento ----------
function renderPagamento(d) {
  const fechado = [...d.por_quitacao].reverse().find((x) => !x.parcial && x.parcelas);
  const p0 = d.de_cada_100.find((x) => x.dias === 0), p7 = d.de_cada_100.find((x) => x.dias === d.tolerancia);
  const resto = d.de_cada_100.filter((x) => x.dias > 0);
  const comExtras = d.modo === "parcelas", w = pal(d);
  const dif = fechado && fechado.prazo_real != null && fechado.prazo_combinado != null ? fechado.prazo_real - fechado.prazo_combinado : null;
  const cartoes = [
    kpi({
      i: 1, cor: "var(--acento)", ic: "relogio", rotulo: "Prazo real de recebimento", valor: fechado?.prazo_real == null ? "—" : `${dec1(fechado.prazo_real)} dias`,
      dica: "Da emissão ao pagamento, na média ponderada pelo valor",
      meta: fechado ? `do que foi pago em ${esc(fechado.mes.curto)}, da emissão ao pagamento` : "sem pagamentos no período",
      rodape: fechado ? [["Prazo combinado", fechado.prazo_combinado == null ? "—" : `${dec1(fechado.prazo_combinado)} dias`],
        ["Dias a mais que o combinado", dec1(dif)]] : [],
    }),
    kpi({
      i: 2, cor: COR.inadimplente, ic: "alerta", rotulo: `Passam de ${d.tolerancia} dias`, valor: p7?.por_100 == null ? "—" : fmt.moeda2(p7.por_100),
      dica: "Do valor que venceu nos últimos 12 meses",
      meta: `de cada R$ 100 que vencem ${p7 ? "não são pagos" : ""} em até ${d.tolerancia} dias`,
      rodape: p0 ? [["Passam do dia do vencimento", fmt.moeda2(p0.por_100)]] : [],
    }),
    kpi({
      i: 3, cor: "var(--s-fat)", ic: "calendario", rotulo: "Atraso médio de quem atrasa", valor: fechado?.atraso_medio == null ? "—" : `${fmt.num(fechado.atraso_medio, 0)} dias`,
      dica: `A média dos dias de atraso ${w.das} ${w.varios} ${w.pagas} com mais de ${d.tolerancia} dias de atraso`,
      meta: fechado ? `em ${contagem(d, fechado.atrasadas)} ${fechado.atrasadas === 1 ? w.paga : w.pagas} com mais de ${d.tolerancia} dias de atraso em ${esc(fechado.mes.curto)}` : "",
      rodape: fechado ? [["Valor pago com atraso", `${fmt.moeda(fechado.valor_atrasado)} · ${fechado.recebido ? pct1(fechado.valor_atrasado / fechado.recebido) : "—"}`]] : [],
    }),
    comExtras ? kpi({
      i: 4, cor: "var(--k-cli)", ic: "moeda", rotulo: "Juros recebidos", valor: fechado ? fmt.moeda(fechado.juros) : "—",
      dica: "Os juros lançados no pagamento das parcelas",
      meta: fechado ? `em ${plural(fechado.com_juros, "parcela paga", "parcelas pagas")} em ${esc(fechado.mes.curto)}` : "",
      rodape: fechado ? [["Abatimentos dados", `${fmt.moeda(fechado.abatimento)} · ${plural(fechado.com_abatimento, "parcela", "parcelas")}`]] : [],
    }) : "",
  ].join("");
  const max = Math.max(0.0001, ...resto.map((x) => x.por_100 || 0));
  const cem = secao(5, "ranking", "De cada R$ 100 que vencem",
    `Do valor que venceu nos últimos 12 meses, quanto passou de cada marca de atraso sem ser pago`,
    resto.some((x) => x.venceu > 0) ? `
    ${p0 && p0.por_100 != null ? `<p class="inad-nota">${icone("info")}<span><b>${fmt.moeda2(p0.por_100)}</b> de cada R$ 100 são pagos depois do dia do vencimento, mas a maior parte entra nos ${d.tolerancia} dias seguintes. Por isso a inadimplência só conta a partir daí.</span></p>` : ""}
    <div class="barras inad-faixas">${resto.map((x) => `
      <div class="barra-l">
        <span class="nome">Passam de ${x.dias} dias</span>
        <span class="trilho"><span class="enche" style="--cor:${COR.inadimplente}" data-largura="${((x.por_100 || 0) / max) * 100}%"></span></span>
        <span class="val">${fmt.moeda2(x.por_100)}<small>${fmt.moedaC(x.passou)} de ${fmt.moedaC(x.venceu)}</small></span>
      </div>`).join("")}
    </div>` : vazio("grafico", "Nada venceu neste recorte nos últimos 12 meses."));
  const vencimento = secao(6, "grafico", "Como foi pago o que venceu em cada mês",
    `Do valor ${w.das} ${w.varios} que venceram no mês, a parte paga em cada prazo e a que segue em aberto`,
    `${legenda(PAGAMENTO)}<div class="grafico inad-grafico" id="inad-vencimento"></div>`);
  const prazos = secao(7, "tendencia", "Prazo combinado × prazo real",
    "Em dias, do que foi pago em cada mês: da emissão ao vencimento (combinado) e da emissão ao pagamento (real), ponderados pelo valor",
    `${legenda([{ nome: "Prazo combinado", cor: "var(--s-ritmo)" }, { nome: "Prazo real de recebimento", cor: "var(--acento)" }])}<div class="grafico inad-grafico" id="inad-prazos"></div>`);
  const tabela = secao(8, "calendario", "Mês a mês", "Pelo mês do pagamento",
    `<div class="tabela-rolagem"><table class="dados inad-cortes">
      <thead><tr><th class="esq">Mês do pagamento</th><th>Recebido</th><th>${d.modo === "titulos" ? "Títulos pagos" : "Parcelas pagas"}</th>
        <th title="${w.pagas.charAt(0).toUpperCase()}${w.pagas.slice(1)} com mais de ${d.tolerancia} dias de atraso">${w.pagas.charAt(0).toUpperCase()}${w.pagas.slice(1)} com atraso</th><th title="Do valor recebido no mês">% do valor</th>
        <th title="A média dos dias de atraso ${w.das} ${w.pagas} com mais de ${d.tolerancia} dias">Atraso médio</th>
        <th>Prazo combinado</th><th>Prazo real</th>${comExtras ? "<th>Juros recebidos</th><th>Abatimentos dados</th>" : ""}</tr></thead>
      <tbody>${[...d.por_quitacao].reverse().map((x, i) => `<tr style="--i:${i}">
        <td class="esq"><b>${esc(x.mes.curto)}</b>${x.parcial ? `<small>em andamento</small>` : ""}</td>
        <td>${fmt.moeda(x.recebido)}</td><td>${fmt.num(x.parcelas)}</td><td>${fmt.num(x.atrasadas)}</td>
        <td>${x.recebido ? pct1(x.valor_atrasado / x.recebido) : "—"}</td>
        <td>${x.atraso_medio == null ? "—" : `${fmt.num(x.atraso_medio, 0)} dias`}</td>
        <td>${dec1(x.prazo_combinado)}</td><td>${dec1(x.prazo_real)}</td>
        ${comExtras ? `<td>${fmt.moeda(x.juros)}</td><td>${fmt.moeda(x.abatimento)}</td>` : ""}</tr>`).join("")}</tbody>
    </table></div>`);
  return `${seloLinha(d)}<section class="kpis ${comExtras ? "n4" : "n3"} secao inad-kpis">${cartoes}</section>${cem}${vencimento}${prazos}${tabela}${metodo(d, 9)}`;
}

function desenharVencimento() {
  const el = document.getElementById("inad-vencimento");
  const d = estado.dados;
  if (!el || !d || d.aba !== "pagamento") return;
  colunasEmpilhadas(el, {
    meses: d.por_vencimento.map((x) => x.mes.curto),
    series: PAGAMENTO,
    valores: d.por_vencimento.map((x) => Object.fromEntries(PAGAMENTO.map((s) => [s.id, x.total ? x[s.id] / x.total : 0]))),
    formato: pct1,
    eixo: (v) => fmt.pct(v, 0),
    total: false,
    teto: 1,
    destaque: d.por_vencimento.length - 1,
    rotulo: "Como foi pago o valor que venceu em cada mês",
    vazio: "Nada venceu nestes meses.",
    extra: (i) => {
      const x = d.por_vencimento[i];
      return `<div class="tt-l"><span>Venceu no mês</span><b>${fmt.moeda(x.total)}</b></div>`
        + `<div class="tt-l"><span>Pago em até ${d.tolerancia} dias</span><b>${x.total ? pct1((x.ate_vencimento + x.ate_7) / x.total) : "—"}</b></div>`
        + (x.parcial ? `<div class="tt-d">Mês em andamento: só o que venceu até ${fmt.dataCurta(d.hoje)}</div>`
          : x.completo ? "" : `<div class="tt-d">Ainda não passaram 60 dias do fim do mês: o que segue em aberto pode ser pago</div>`);
    },
  });
}

function desenharPrazos() {
  const el = document.getElementById("inad-prazos");
  const d = estado.dados;
  if (!el || !d || d.aba !== "pagamento") return;
  linhas(el, {
    meses: d.por_quitacao.map((x) => x.mes.curto),
    series: [{ id: "prazo_combinado", nome: "Prazo combinado", cor: "var(--s-ritmo)" }, { id: "prazo_real", nome: "Prazo real", cor: "var(--acento)" }],
    valores: d.por_quitacao.map((x) => ({ prazo_combinado: x.prazo_combinado, prazo_real: x.prazo_real })),
    formato: (v) => `${dec1(v)} dias`,
    eixo: (v) => fmt.num(v, 0),
    destaque: d.por_quitacao.length - 1,
    rotulo: "Prazo combinado e prazo real de recebimento, em dias, por mês do pagamento",
    vazio: "Nenhum pagamento nestes meses.",
    extra: (i) => {
      const x = d.por_quitacao[i];
      const dif = x.prazo_real != null && x.prazo_combinado != null ? x.prazo_real - x.prazo_combinado : null;
      return (dif == null ? "" : `<div class="tt-l"><span>Dias a mais que o combinado</span><b>${dec1(dif)}</b></div>`)
        + `<div class="tt-l"><span>Recebido no mês</span><b>${fmt.moeda(x.recebido)}</b></div>`
        + (x.parcial ? `<div class="tt-d">Mês em andamento</div>` : "");
    },
  });
}

// ---------- como é calculado ----------
function metodo(d, i) {
  const t = d.tolerancia, um = unidade(d, 1), varios = unidade(d, 2), w = pal(d);
  const comuns = `
    <li><b>O que entra:</b> os títulos de venda a cliente do cadastro que não foram cancelados. Venda a funcionário,
      fornecedor ou produtor fica fora.</li>
    <li><b>${d.modo === "titulos" ? "Por título, por enquanto" : "Parcela a parcela"}:</b> ${d.modo === "titulos"
      ? "as parcelas uma a uma ainda não chegaram do computador da empresa. Até lá, cada título conta pelo vencimento da última parcela e pelo que falta pagar dele."
      : "cada parcela conta pelo próprio vencimento e pelo que falta pagar (o valor menos o que já foi recebido). Num título de 3 parcelas com a primeira paga e a segunda atrasada, só a segunda é inadimplência, e desde o dia em que ela passou do prazo."}</li>
    <li><b>Inadimplente:</b> ${um} em aberto ${w.vencida} há mais de ${t} dias corridos. De 1 a ${t} dias é <b>Vencido</b> (a
      tolerância: a maior parte é paga nesses dias) e até o dia do vencimento é <b>A vencer</b>.</li>
    <li><b>Hoje:</b> ${fmt.data(d.hoje)}, o dia da cópia do banco do ERP de onde vieram os números.</li>
    <li><b>De quem é:</b> do vendedor que tem o cliente na carteira hoje, mesmo que outro tenha feito a venda. O
      supervisor é o do cadastro do ERP. A região é a da equipe do vendedor (o Edir é da BA); quem não tem equipe é
      Terceirizado e só aparece para quem vê todos os vendedores.</li>
    <li><b>Por que difere de outras páginas:</b> o Manejo da Base soma o que falta do título, pelo vencimento da última
      parcela. Aqui cada parcela conta sozinha, pelo vencimento dela e pelo que falta dela. A Reavaliação de Crédito conta
      igual a esta página, mas pela emissão e pelo vendedor do título (o parecer de um limite novo, lá, segue por título).</li>`;
  // uma função por aba: só a da aba aberta é montada (a lista de alertas, por exemplo, só vem na de cobrança)
  const daAba = {
    geral: () => `
    <li><b>% das vendas a prazo:</b> o valor inadimplente dividido pelo total dos títulos emitidos nos 365 dias até o dia.</li>
    <li><b>% do que está em aberto:</b> o valor inadimplente dividido por tudo o que há a receber, vencido ou não.</li>
    <li><b>Comparações:</b> o fim do mês anterior e a média dos 6 fins de mês anteriores. Subir é vermelho, cair é verde.</li>
    <li><b>Evolução:</b> o ERP só guarda o estado de hoje, então o fim de cada mês é refeito pelas datas: ${w.a} ${um} ${w.emitida} até o dia, ainda não ${w.paga} no dia e ${w.vencida} há mais de ${t} dias naquele dia. ${w.A}
      que segue em aberto entra pelo que falta hoje (o pagamento em parte não tem data), a carteira é a de hoje, o título
      cancelado depois some e ${w.a} ${um} com o vencimento alterado conta pelo novo.</li>
    <li><b>Entrou × foi regularizado:</b> ${w.a} ${um} entra no mês em que completa ${t + 1} dias de atraso, pelo valor ${w.dela}. O
      que já foi pago é a diferença para o que segue em aberto hoje.</li>`,
    cobranca: () => `
    <li><b>A lista:</b> os clientes com pelo menos ${w.uma} ${um} inadimplente. Total em aberto é tudo o que o cliente tem a
      pagar, vencido ou não; o limite é o do cadastro.</li>
    <li><b>Última compra:</b> a venda mais recente, à vista ou a prazo. <b>Último pagamento:</b> ${w.a} ${um} ${w.paga} mais recente.</li>
    <li><b>Meses com atraso:</b> em quantos dos últimos 12 meses o cliente teve ${um} que passou de ${t} dias de atraso (${w.paga} depois ou ainda em aberto).</li>
    <li><b>Alertas:</b> ${d.alertas.map((a) => `<b>${esc(a.nome)}</b>: ${esc(a.descricao.charAt(0).toLowerCase() + a.descricao.slice(1))}`).join(" ")}</li>
    <li><b>Vendido a quem já devia:</b> conta todo cliente do recorte que recebeu venda a prazo com dívida de mais de ${t}
      dias, mesmo os que já pagaram depois.</li>
    <li><b>Excel e PDF:</b> as linhas da tela, na ordem da tela, com os filtros no cabeçalho.</li>`,
    vendedores: () => `
    <li><b>% das vendas a prazo:</b> o valor inadimplente dividido pelo total dos títulos emitidos em 365 dias para os
      clientes da linha.</li>
    <li><b>Pontualidade:</b> do valor que venceu nos últimos 12 meses (até mais de ${t} dias atrás), a parte paga até ${t}
      dias depois do vencimento. O que segue em aberto conta como não pago em dia.</li>
    <li><b>Cidade e área:</b> as do cadastro do cliente. <b>Prazo combinado:</b> o prazo de cada título, como foi vendido.</li>`,
    pagamento: () => `
    <li><b>De cada R$ 100 que vencem:</b> do valor que venceu nos 12 meses até cada marca (para dar tempo de passar),
      quanto não foi pago até ela.</li>
    <li><b>Como foi pago o que venceu:</b> pelo mês do vencimento. ${w.A} ${um} em aberto entra pelo valor inteiro, para as
      partes somarem 100%.</li>
    <li><b>Prazo combinado e prazo real:</b> da emissão ao vencimento e da emissão ao pagamento, em dias, na média
      ponderada pelo valor ${w.das} ${varios} ${w.pagas} no mês.</li>
    <li><b>Atraso médio de quem atrasa:</b> a média dos dias de atraso ${w.das} ${varios} ${w.pagas} com mais de ${t} dias de atraso.</li>
    ${d.modo === "parcelas" ? `<li><b>Juros e abatimentos:</b> os lançados no pagamento de cada parcela, pelo mês do pagamento.</li>` : ""}`,
  }[d.aba]();
  return `
  <section class="cartao secao entra metodo" style="--i:${i}">
    <details>
      <summary>
        <h3>${icone("info")}Como é calculado</h3>
        <span class="sub">O que conta como inadimplência e de onde sai cada número desta aba</span>
      </summary>
      <div class="metodo-corpo"><ol class="metodo-passos">${comuns}${daAba}</ol></div>
    </details>
  </section>`;
}
