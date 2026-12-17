// Página Premiações: os vendedores (a página "Premiacao Vendedores" do Power BI), os supervisores (os regulamentos de
// nov/2026: um quadro por supervisor, com as parcelas, a trava, o bônus e o desconto) e a Comissão (a comissão dos
// vendedores das equipes BA e ES e, num total só por produto, a dos terceirizados e PJ), uma aba para cada, como as abas
// da página de Metas. A conta fica no servidor
// (bi/premiacoes.py); aqui é a apresentação: os cartões, as tabelas dos vendedores e da comissão (que viram imagem para
// o WhatsApp), os quadros dos supervisores, a comissão por produto e o passo a passo. As abas e os quadros que cada
// pessoa vê vêm do servidor (Premiações › Configurar › Acesso por usuário; na Comissão, também quais dos três quadros
// dela: Comissão dos vendedores, Comissão por produto e Terceirizados e PJ); o PDF da tabela da aba e o Excel da Comissão
// são montados lá também. Na Comissão, os filtros de vendedores e de rotas (a área do cliente; um ou vários de cada, na
// lista de seleção múltipla) recortam a aba no servidor, e o PDF e o Excel saem com eles.
import { api, esc, fmt, icone, animarContadores, animarEntradas, ligarTooltips, guardar, ler, toast, irParaLogin, MESES } from "./util.js";
import { ligarCaptura } from "./relatorio.js";
import { multiSelecao } from "./multiselecao.js";

const ABAS = {
  vendedores: { titulo: "Vendedores", icone: "usuario" },
  supervisores: { titulo: "Supervisores", icone: "pessoas" },
  comissao: { titulo: "Comissão", icone: "moeda" },
};
const nomeMes = (m) => MESES[m - 1][0].toUpperCase() + MESES[m - 1].slice(1);
// Os quadros da aba Comissão (bi/premiacoes.py QUADROS_COMISSAO); a resposta traz os que a pessoa vê.
const QUADROS_COMISSAO = ["vendedores", "produtos", "terceirizados"];
const veQuadro = (d, q) => (d.quadros || QUADROS_COMISSAO).includes(q);

let ctx = null;
// vendedor: o da Comissão por produto; filtroVendedores e filtroRotas: os filtros da aba Comissão (vazio = todos; as
// rotas são o código da área ou "sem", sem área no cadastro).
const estado = { aba: "vendedores", mes: null, dados: null, pedido: 0, abertos: new Set(), vendedor: null,
  filtroVendedores: [], filtroRotas: [] };
// As listas de seleção múltipla dos filtros (multiselecao.js). Ela só lida com códigos numéricos: a rota "sem" vai
// como -1 nela.
let filtroV = null, filtroR = null, opcoesR = null;
const SEM_ROTA = -1;
const paraLista = (rota) => (rota === "sem" ? SEM_ROTA : rota);
const daLista = (id) => (id === SEM_ROTA ? "sem" : id);
// "124,141" do endereço: só os códigos válidos
const lerLista = (texto, valido) => (texto || "").split(",").filter((x) => valido.test(x)).map((x) => (x === "sem" ? x : Number(x)));

export function montarPremiacoes(container, contexto) {
  ctx = contexto;
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const salvo = ler("mv-premiacoes", {});
  // Sem aba no endereço nem guardada, o servidor abre a primeira do acesso.
  estado.aba = ABAS[q.get("aba")] ? q.get("aba") : ABAS[salvo.aba] ? salvo.aba : null;
  estado.mes = /^\d{4}-\d{2}$/.test(q.get("m") || "") ? q.get("m") : null;
  estado.filtroVendedores = lerLista(q.get("v"), /^\d+$/);
  estado.filtroRotas = lerLista(q.get("r"), /^(\d+|sem)$/);
  estado.dados = null;

  container.innerHTML = `
    <div class="controles entra" style="--i:0">
      <div class="visoes" role="tablist" aria-label="Premiações" id="p-abas">
        <span class="indicador"></span>
        ${Object.entries(ABAS).map(([id, a]) => `<button class="visao" role="tab" data-aba="${id}">${icone(a.icone)}${a.titulo}</button>`).join("")}
      </div>
      <div class="filtros">
        <label class="campo" title="Mês"><span class="ic-campo">${icone("calendario")}</span><select id="p-mes" aria-label="Mês"></select></label>
        <label class="campo" title="Ano"><span class="ic-campo">${icone("funil")}</span><select id="p-ano" aria-label="Ano"></select></label>
        <div class="pr-filtro" id="p-vendedores" hidden></div>
        <div class="pr-filtro" id="p-rotas" title="Rotas: a área do cliente no cadastro" hidden></div>
        <button class="btn" type="button" id="p-pdf" title="Baixa a tabela desta aba em PDF, no mês escolhido" disabled>${icone("arquivo")}<span>Baixar PDF</span></button>
        <button class="btn" type="button" id="p-excel" title="Baixa a comissão do mês escolhido em Excel: a tabela dos vendedores, a comissão por produto de cada um, a de promotor e a dos terceirizados e PJ" disabled hidden>${icone("abaixo")}<span>Baixar Excel</span></button>
        ${ctx.admin ? `<a class="btn btn-config" href="#/config-premiacoes" title="Faixas dos vendedores, regras e metas dos supervisores, brindes da comissão e o acesso de cada pessoa">${icone("ajustes")}<span>Configurar</span></a>` : ""}
      </div>
    </div>
    <div id="pr-avisos"></div>
    <div id="pr-conteudo"><div class="grade secao">
      <div class="kpis n4"><div class="esqueleto" style="height:170px"></div><div class="esqueleto" style="height:170px"></div><div class="esqueleto" style="height:170px"></div><div class="esqueleto" style="height:170px"></div></div>
      <div class="esqueleto" style="height:420px"></div></div>
    </div>`;

  container.querySelectorAll("[data-aba]").forEach((b) => b.addEventListener("click", () => {
    if (estado.aba === b.dataset.aba) return;
    estado.aba = b.dataset.aba;
    marcarAba();
    carregar();
  }));
  container.querySelector("#p-ano").addEventListener("change", (e) => {
    const d = estado.dados;
    const doAno = d ? d.meses.filter((m) => m.valor.startsWith(e.target.value)) : [];
    const mesAtual = estado.mes ? estado.mes.slice(5) : "";
    const mesmo = doAno.find((m) => m.valor.slice(5) === mesAtual);
    estado.mes = (mesmo || doAno[0] || {}).valor || null;
    carregar();
  });
  container.querySelector("#p-mes").addEventListener("change", (e) => { estado.mes = e.target.value; carregar(); });
  filtroV = multiSelecao(container.querySelector("#p-vendedores"), {
    rotulo: "Vendedores", icone: "usuario", todos: "Todos os vendedores", plural: "vendedores", busca: "Buscar vendedor",
    classe: "curto", nomesAte: 1, itens: [], selecionados: estado.filtroVendedores,
    grupos: [{ id: "BA", nome: "BA" }, { id: "ES", nome: "ES" }, { id: "OUTROS", nome: "Outros" }, { id: "TERC", nome: "Terceirizados e PJ" }],
    aoAplicar: (lista) => {
      estado.filtroVendedores = lista;
      // as rotas escolhidas ficam se algum dos vendedores novos tem movimento nelas
      const rotas = estado.dados?.filtros?.rotas || [];
      if (lista.length) {
        estado.filtroRotas = estado.filtroRotas.filter((id) => {
          const r = rotas.find((x) => x.id === id);
          return !r || r.vendedores.some((v) => lista.includes(v));
        });
      }
      carregar();
    },
  });
  opcoesR = {
    rotulo: "Rotas", icone: "mapa", todos: "Todas as rotas", plural: "rotas", busca: "Buscar rota",
    classe: "curto", nomesAte: 1, itens: [], selecionados: estado.filtroRotas.map(paraLista),
    aoAplicar: (lista) => { estado.filtroRotas = lista.map(daLista); carregar(); },
  };
  filtroR = multiSelecao(container.querySelector("#p-rotas"), opcoesR);
  container.querySelector("#p-pdf").addEventListener("click", (e) => baixar("pdf", e.currentTarget));
  container.querySelector("#p-excel").addEventListener("click", (e) => baixar("excel", e.currentTarget));
  container.querySelector("#pr-conteudo").addEventListener("click", aoClicar);
  container.querySelector("#pr-conteudo").addEventListener("change", (e) => {
    if (e.target.id === "p-com-vendedor") trocarVendedor(Number(e.target.value));
  });
  window.addEventListener("resize", posicionarIndicador);
  marcarAba();
  carregar();
}

export function recarregarPremiacoes() { if (ctx) carregar(true); }

function marcarAba(abas) {
  document.querySelectorAll("#p-abas [data-aba]").forEach((b) => {
    if (abas) b.hidden = !abas.includes(b.dataset.aba);
    b.classList.toggle("ativa", b.dataset.aba === estado.aba);
    b.setAttribute("aria-selected", b.dataset.aba === estado.aba);
  });
  posicionarIndicador();
}

function posicionarIndicador() {
  const ativo = document.querySelector("#p-abas .visao.ativa");
  const ind = document.querySelector("#p-abas .indicador");
  if (!ativo || !ind) return;
  const primeira = !ind.style.width;
  if (primeira) ind.style.transition = "none";
  ind.style.transform = `translate(${ativo.offsetLeft}px, ${ativo.offsetTop}px)`;
  ind.style.width = ativo.offsetWidth + "px";
  ind.style.height = ativo.offsetHeight + "px";
  if (primeira) { void ind.offsetWidth; ind.style.transition = ""; }
}

function atualizarUrl() {
  if (estado.aba) guardar("mv-premiacoes", { aba: estado.aba });
  if (!location.hash.startsWith("#/premiacoes")) return; // trocou de página enquanto carregava
  const p = new URLSearchParams();
  if (estado.aba) p.set("aba", estado.aba);
  if (estado.mes) p.set("m", estado.mes);
  if (estado.aba === "comissao" && estado.filtroVendedores.length) p.set("v", estado.filtroVendedores.join(","));
  if (estado.aba === "comissao" && estado.filtroRotas.length) p.set("r", estado.filtroRotas.join(","));
  const s = p.toString();
  history.replaceState(null, "", `#/premiacoes${s ? `?${s}` : ""}`);
}

// O que a aba mostra: sem linhas (nenhum vendedor do acesso no mês), o PDF e o Excel ficam desligados. Na Comissão, o
// resumo dos terceirizados e PJ também conta.
const temTabela = (d) => d && (d.aba === "supervisores" ? d.supervisores.length > 0
  : d.vendedores.length > 0 || (d.aba === "comissao" && (d.terceirizados?.produtos.length || 0) > 0));

async function carregar(silencioso = false) {
  const conteudo = document.getElementById("pr-conteudo");
  if (!conteudo) return;
  const pedido = ++estado.pedido;
  if (estado.dados) conteudo.classList.add("recarregando");
  const pdf = document.getElementById("p-pdf");
  const excel = document.getElementById("p-excel");
  if (pdf) pdf.disabled = true;
  if (excel) excel.disabled = true;
  atualizarUrl();
  try {
    const p = new URLSearchParams();
    if (estado.aba) p.set("aba", estado.aba);
    if (estado.mes) p.set("mes", estado.mes);
    if (estado.aba === "comissao") {
      if (estado.filtroVendedores.length) p.set("vendedor", estado.filtroVendedores.join(","));
      if (estado.filtroRotas.length) p.set("rota", estado.filtroRotas.join(","));
    }
    const d = await api(`/api/premiacoes?${p}`);
    if (pedido !== estado.pedido) return;
    estado.dados = d;
    estado.aba = d.aba;
    estado.mes = d.mes.valor;
    atualizarUrl();
    marcarAba(d.abas);
    if (pdf) pdf.disabled = !temTabela(d);
    if (excel) { // só a Comissão sai em Excel
      excel.hidden = d.aba !== "comissao";
      excel.disabled = !temTabela(d);
    }
    preencherPeriodo(d);
    preencherFiltros(d);
    ctx.subtitulo(d);
    document.getElementById("pr-avisos").innerHTML = (d.avisos || [])
      .map((a) => `<div class="aviso">${icone("alerta")}<span>${esc(a)}</span></div>`).join("");
    conteudo.innerHTML = d.aba === "supervisores" ? renderSupervisores(d) : d.aba === "comissao" ? renderComissao(d) : renderVendedores(d);
    ligarCaptura(conteudo);
    animarContadores(conteudo);
    animarEntradas(conteudo);
    ligarTooltips(conteudo);
  } catch (e) {
    if (pedido !== estado.pedido) return;
    if (e.status === 403 && estado.aba) { // a aba guardada não é do acesso: o servidor abre a primeira que for
      estado.aba = null;
      return carregar(silencioso);
    }
    if (e.status === 403) { // nenhuma aba do acesso (como em Metas): sem abas, mês, ano, PDF nem Excel
      marcarAba([]);
      document.querySelector("#p-abas")?.closest(".controles")?.setAttribute("hidden", "");
      document.getElementById("subtitulo-pagina").innerHTML = "<span>Nenhuma aba liberada</span>";
    }
    if (e.status === 400 && estado.aba === "comissao" && (estado.filtroVendedores.length || estado.filtroRotas.length)) {
      estado.filtroVendedores = []; // vendedor ou rota que não valem mais: volta para todos
      estado.filtroRotas = [];
      filtroV?.limpar();
      filtroR?.limpar();
      if (!silencioso) toast(e.message, "erro");
      return carregar(silencioso);
    }
    if (e.status === 400 && estado.mes) { // mês guardado sem meta: volta para o mês dos dados
      estado.mes = null;
      if (!silencioso) toast(e.message, "erro");
      return carregar(silencioso);
    }
    // 503: os dados da aba ainda não chegaram do computador da empresa (não é erro)
    const espera = e.status === 503;
    const msg = espera || e.status === 403 ? e.message.charAt(0).toUpperCase() + e.message.slice(1) : e.message;
    conteudo.innerHTML = `<div class="cartao secao vazio">${icone(e.status === 403 ? "cadeado" : espera ? "relogio" : "alerta")}<p>${e.status === 403 || espera ? "" : "Não foi possível carregar: "}${esc(msg)}</p></div>`;
    if (!silencioso && e.status !== 403 && !espera) toast(e.message, "erro");
  } finally {
    if (pedido === estado.pedido) conteudo.classList.remove("recarregando");
  }
}

function preencherPeriodo(d) {
  const anos = [...new Set(d.meses.map((m) => m.valor.slice(0, 4)))];
  const ano = d.mes.valor.slice(0, 4);
  document.getElementById("p-ano").innerHTML = anos.map((a) => `<option value="${a}"${a === ano ? " selected" : ""}>${a}</option>`).join("");
  document.getElementById("p-mes").innerHTML = d.meses.filter((m) => m.valor.startsWith(ano))
    .map((m) => `<option value="${m.valor}"${m.valor === d.mes.valor ? " selected" : ""}>${nomeMes(Number(m.valor.slice(5)))}</option>`).join("");
}

// Os filtros da Comissão (só nela), um ou vários de cada: os vendedores do mês por equipe (os terceirizados e PJ à
// parte) e as rotas do mês; com vendedores escolhidos, só as rotas em que algum deles teve venda, devolução ou brinde.
function preencherFiltros(d) {
  const f = d.aba === "comissao" ? d.filtros : null;
  document.querySelectorAll(".pr-filtro").forEach((c) => { c.hidden = !f; });
  if (!f) return;
  estado.filtroVendedores = f.vendedor || [];
  estado.filtroRotas = f.rota || [];
  const grupo = (v) => (v.terceirizado ? "TERC" : v.estado === "BA" || v.estado === "ES" ? v.estado : "OUTROS");
  filtroV.definir(f.vendedores.map((v) => ({ id: v.id, nome: v.nome, grupo: grupo(v) })), estado.filtroVendedores);
  const escolhidos = new Set(estado.filtroVendedores);
  const rotas = f.rotas.filter((r) => !escolhidos.size || estado.filtroRotas.includes(r.id)
    || r.vendedores.some((v) => escolhidos.has(v)));
  opcoesR.todos = !escolhidos.size ? "Todas as rotas" : escolhidos.size === 1 ? "Todas as rotas dele" : "Todas as rotas deles";
  filtroR.definir(rotas.map((r) => ({ id: paraLista(r.id), nome: r.nome })), estado.filtroRotas.map(paraLista));
}

// O filtro no título das tabelas (e da imagem para o WhatsApp) e no nome da imagem.
const comFiltro = (d, texto) => (d.filtros?.rotulo ? `${texto} · ${d.filtros.rotulo}` : texto);
const sufixoArquivo = (d) => (d.filtros?.rotulo ? `-${d.filtros.rotulo.normalize("NFD").replace(/[̀-ͯ]/g, "")
  .toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}` : "");

// O PDF da tabela da aba aberta (ou o Excel da Comissão), montado agora no servidor com o acesso de quem baixa.
async function baixar(formato, botao) {
  const d = estado.dados;
  if (!d) return;
  const p = new URLSearchParams({ aba: d.aba, mes: d.mes.valor });
  if (d.aba === "comissao" && d.filtros) { // o PDF e o Excel saem com os filtros da tela
    if (d.filtros.vendedor) p.set("vendedor", d.filtros.vendedor.join(","));
    if (d.filtros.rota) p.set("rota", d.filtros.rota.join(","));
  }
  botao.disabled = true;
  botao.classList.add("girando");
  toast(`Montando o ${formato === "excel" ? "Excel" : "PDF"}…`);
  try {
    const r = await fetch(`/api/premiacoes/${formato}?${p}`);
    if (r.status === 401) return irParaLogin();
    if (!r.ok) {
      let msg = `erro ${r.status}`;
      try { msg = (await r.json()).erro || msg; } catch { /* sem corpo */ }
      throw new Error(msg);
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await r.blob());
    link.download = nomeDoArquivo(r.headers.get("Content-Disposition")) || `Premiações.${formato === "excel" ? "xlsx" : "pdf"}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    toast("Arquivo salvo em Downloads.");
  } catch (err) {
    toast(err.message, "erro");
  } finally {
    botao.classList.remove("girando");
    botao.disabled = !temTabela(estado.dados);
  }
}

function nomeDoArquivo(cabecalho) {
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(cabecalho || "");
  if (utf8) { try { return decodeURIComponent(utf8[1]); } catch { /* usa o outro */ } }
  return /filename="([^"]+)"/i.exec(cabecalho || "")?.[1];
}

function aoClicar(e) {
  const linha = e.target.closest("tr[data-vendedor]");
  if (linha) {
    trocarVendedor(Number(linha.dataset.vendedor));
    document.getElementById("p-com-det")?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  const b = e.target.closest("[data-abrir]");
  if (!b) return;
  const id = b.dataset.abrir;
  if (estado.abertos.has(id)) estado.abertos.delete(id); else estado.abertos.add(id);
  const alvo = document.getElementById(`p-det-${id}`);
  if (alvo) alvo.hidden = !estado.abertos.has(id);
  b.setAttribute("aria-expanded", estado.abertos.has(id));
  b.querySelector(".rot").textContent = estado.abertos.has(id) ? "Esconder" : b.dataset.rotulo;
}

// ---------- apoio ----------
function kpi({ i, cor, ic, rotulo, valor, contar, formato = "moeda2", meta, rodape = [], extra = "" }) {
  return `
  <article class="cartao kpi kpi-simples entra" style="--i:${i};--cor:${cor}">
    <div class="kpi-cab"><span class="kpi-rotulo"><span class="kpi-icone">${icone(ic)}</span>${rotulo}</span>${extra}</div>
    <div class="kpi-corpo"><div>
      <div class="kpi-valor"${contar != null ? ` data-contar="${contar}" data-fmt="${formato}"` : ""}>${valor}</div>
      <div class="kpi-meta">${meta}</div>
    </div></div>
    ${rodape.length ? `<div class="kpi-rodape">${rodape.map(([a, b]) => `<div class="linha-r"><span>${a}</span><b>${b}</b></div>`).join("")}</div>` : ""}
  </article>`;
}

function seloSituacao(d) {
  return d.situacao === "final"
    ? `<span class="pr-selo final" title="O mês já fechou">${icone("certo")}Final</span>`
    : `<span class="pr-selo prevista" title="O mês ainda está em andamento: o valor muda até o fim dele">${icone("relogio")}Prevista</span>`;
}

const corPct = (pct, faixas) => {
  if (pct == null) return "var(--linha-forte)";
  const max = faixas.length ? faixas[faixas.length - 1].min : 1;
  if (pct + 1e-9 >= max) return "var(--ok-forte)";
  if (faixas.length && pct + 1e-9 >= faixas[0].min) return "var(--atencao-forte)";
  return "var(--ruim-forte)";
};

function barraPct(pct, cor) {
  const largura = Math.max(0, Math.min(1, pct || 0)) * 100;
  return `<span class="pct-cel"><span class="mini"><i style="--c:${cor};width:0" data-largura="${largura}%"></i></span><b>${fmt.pct(pct)}</b></span>`;
}

// 91% sem casa decimal; 92,5% com uma (91 × 100 dá 91,000…01 em ponto flutuante).
const pctFaixa = (v) => fmt.pct(v, Math.abs(v * 100 - Math.round(v * 100)) < 1e-6 ? 0 : 1);
const textoFaixa = (f) => `${pctFaixa(f.min)} → ${fmt.moeda2(f.valor)}`;

// ---------- vendedores ----------
function renderVendedores(d) {
  const t = d.total, f = d.faixas;
  const doAcesso = d.vendedores.length;
  if (!doAcesso) {
    return `<section class="cartao secao vazio entra" style="--i:1">${icone("usuario")}<p>Nenhum vendedor do seu acesso tem meta de clientes em ${esc(d.mes.rotulo)}.</p></section>`;
  }
  const totalPagar = kpi({
    i: 1, cor: "var(--ok-forte)", ic: "trofeu", rotulo: "Total da premiação", valor: fmt.moeda2(0), contar: t.premio,
    extra: seloSituacao(d),
    meta: `<b>${t.premiados}</b> de ${t.vendedores} vendedor${t.vendedores === 1 ? "" : "es"} com prêmio em ${esc(d.mes.rotulo)}`,
  });
  const clientes = kpi({
    i: 2, cor: "var(--k-cli)", ic: "pessoas", rotulo: "Clientes atendidos", valor: fmt.num(t.atendidos),
    meta: `de <b>${fmt.num(t.meta)}</b> na meta (${fmt.pct(t.pct)})`,
    rodape: [["Sem prêmio", fmt.num(t.vendedores - t.premiados)]],
  });
  const faixas = kpi({
    i: 3, cor: "var(--s-fat)", ic: "alvo", rotulo: "Faixas", valor: `${f.length} faixa${f.length === 1 ? "" : "s"}`,
    meta: "a maior faixa atingida vale (elas não se somam)",
    rodape: f.map((x) => [`a partir de ${pctFaixa(x.min)} da meta`, fmt.moeda2(x.valor)]),
  });
  const quase = d.vendedores.filter((v) => v.proxima && v.proxima.faltam <= 3)
    .sort((a, b) => a.proxima.faltam - b.proxima.faltam || a.nome.localeCompare(b.nome));
  const perto = kpi({
    i: 4, cor: "var(--atencao-forte)", ic: "tendencia", rotulo: "Perto da próxima faixa", valor: fmt.num(quase.length),
    meta: d.situacao === "final" ? "no fechamento do mês, a até 3 clientes da faixa seguinte" : "a até 3 clientes da faixa seguinte",
    rodape: [...quase.slice(0, 4).map((v) => [esc(v.nome), `faltam ${v.proxima.faltam} → ${fmt.moeda2(v.proxima.valor)}`]),
      ...(quase.length > 4 ? [[`e mais ${quase.length - 4}`, ""]] : [])],
  });
  return `<section class="kpis secao n4 pr-kpis">${totalPagar}${clientes}${faixas}${perto}</section>
    ${tabelaVendedores(d, 5)}
    ${comoVendedores(d, 6)}`;
}

function tabelaVendedores(d, i) {
  const f = d.faixas, t = d.total;
  const linhas = d.vendedores.map((v, k) => {
    const cor = corPct(v.pct, f);
    const prox = v.proxima
      ? `faltam <b>${fmt.num(v.proxima.faltam)}</b> cliente${v.proxima.faltam === 1 ? "" : "s"} → ${fmt.moeda2(v.proxima.valor)}`
      : `<span class="pr-ok">${icone("estrela")}faixa máxima</span>`;
    return `<tr style="--i:${k}">
      <td class="rotulo">${esc(v.nome)}${v.equipe === "EDIR" && !/edir/i.test(v.nome) ? " <small>(Edir)</small>" : ""}${v.aprovada ? ` <span class="sug-aprovada" title="Meta aprovada no painel">${icone("visto")}</span>` : ""}</td>
      <td class="centro">${esc(v.estado)}</td>
      <td>${fmt.num(v.meta)}</td>
      <td>${fmt.num(v.atendidos)}</td>
      <td style="color:${cor};font-weight:700">${fmt.pct(v.pct)}</td>
      <td class="centro">${v.faixa ? pctFaixa(v.faixa.min) : "—"}</td>
      <td class="total">${v.premio ? fmt.moeda2(v.premio) : "—"}</td>
      <td class="esq">${prox}</td></tr>`;
  }).join("");
  const corpo = `
    <div class="relatorio-cab">
      <img src="/img/logo-maisvida.png" alt="Mais Vida">
      <div>
        <div class="rt">Premiação dos vendedores · ${esc(d.mes.rotulo)}</div>
        <div class="rs">${d.situacao === "final" ? "Mês fechado" : "Prevista (mês em andamento)"} · dados até ${fmt.semana(d.data_ref)}, ${fmt.data(d.data_ref)}</div>
      </div>
      <div class="rl">${f.map((x) => `<span>${esc(textoFaixa(x))}</span>`).join("")}</div>
    </div>
    <table class="relatorio-tabela pr-tabela">
      <thead><tr><th>Vendedor</th><th>Estado</th><th>Meta clientes</th><th>Atendidos</th><th>% da meta</th><th>Faixa</th>
        <th class="total">Prêmio</th><th>Próxima faixa</th></tr></thead>
      <tbody>${linhas}</tbody>
      <tfoot><tr><td class="rotulo">Total</td><td></td><td>${fmt.num(t.meta)}</td><td>${fmt.num(t.atendidos)}</td>
        <td>${fmt.pct(t.pct)}</td><td class="centro">${t.premiados} de ${t.vendedores}</td><td class="total">${fmt.moeda2(t.premio)}</td><td></td></tr></tfoot>
    </table>`;
  const arquivo = `premiacao-vendedores-${d.mes.valor}`;
  return `
  <section class="cartao secao entra" style="--i:${i}">
    <div class="cartao-cab">
      <div><h3>${icone("trofeu")}Premiação dos vendedores</h3>
        <p class="sub">Clientes atendidos no mês sobre a META CLIENTE (planilha de metas ou aprovada no painel, com ✓) · o total de atendidos não repete cliente atendido por dois vendedores</p></div>
      <div class="acoes-relatorio">
        <button class="btn" data-captura="copiar" data-arquivo="${arquivo}" title="Copia a tabela como imagem para colar no WhatsApp">${icone("disco")}Copiar imagem</button>
        <button class="btn icone" data-captura="baixar" data-arquivo="${arquivo}" title="Baixar a tabela como imagem (PNG)">${icone("abaixo")}</button>
      </div>
    </div>
    <div class="tabela-rolagem relatorio-rolagem"><div class="relatorio">${corpo}</div></div>
  </section>`;
}

function comoVendedores(d, i) {
  const f = d.faixas;
  return `
  <section class="cartao secao entra metodo" style="--i:${i}">
    <details>
      <summary>
        <h3>${icone("info")}Como a premiação dos vendedores é calculada</h3>
        <span class="sub">A conta da página "Premiacao Vendedores" do Power BI, com as faixas em vigor</span>
      </summary>
      <div class="metodo-corpo">
        <ol class="metodo-passos">
          <li><b>Quem entra:</b> os vendedores com META CLIENTE maior que zero no mês, na planilha METAS.xlsx ou na meta
            aprovada no painel (que substitui a planilha).</li>
          <li><b>Atendidos:</b> clientes distintos com venda não cancelada no mês, pelo vendedor da venda. É a mesma conta
            dos "clientes realizados" da página de Metas; devolução não tira o cliente.</li>
          <li><b>% da meta:</b> atendidos ÷ META CLIENTE.</li>
          <li><b>Prêmio:</b> o da maior faixa atingida: ${f.map((x) => `a partir de <b>${pctFaixa(x.min)}</b>, <b>${fmt.moeda2(x.valor)}</b>`).join("; ")}.
            Abaixo da primeira faixa, nada. As faixas ficam em Premiações › Configurar.</li>
          <li><b>Próxima faixa:</b> quantos clientes atendidos a mais o vendedor precisa para subir de faixa.</li>
        </ol>
        <h4>Diferenças em relação ao Power BI</h4>
        <ul class="metodo-passos">
          <li>O total da premiação é a soma dos prêmios. O Power BI aplicava a faixa ao % do total, o que não servia para pagar.</li>
          <li>Enquanto o mês está em andamento, o prêmio aparece como previsto.</li>
        </ul>
      </div>
    </details>
  </section>`;
}

// ---------- supervisores ----------
const FORMATO = {
  faturamento: (v) => fmt.moeda(v), mix: (v) => fmt.pct(v), positivacao: (v) => fmt.num(v),
  novos: (v) => fmt.num(v), reativacao: (v) => fmt.num(v),
};

// O alcance arredondado para baixo: 89,96% aparece como 89,9%, não como 90,0% ao lado de uma parcela zerada.
const pctBaixo = (v, casas = 1) => (v == null ? "—"
  : fmt.pct(Math.floor(v * 100 * 10 ** casas + 1e-6) / (100 * 10 ** casas), casas));

// "DEVOLUÇÃO IMPRÓPRIA - VENCIDO" -> "Devolução imprópria - vencido"; "QUEIJO MUSSARELA 4KG" -> "Queijo mussarela 4kg"
const nomeLegivel = (nome) => { const s = String(nome || "").toLowerCase(); return s.charAt(0).toUpperCase() + s.slice(1); };
// "DEVOLUÇÃO - ERRO DE LANÇAMENTO" -> "erro de lançamento"
const motivoDaMeta = (nome) => String(nome || "").replace(/^DEVOLU\S*\s*-\s*/i, "").toLowerCase();
const emLista = (itens) => (itens.length <= 1 ? itens.join("") : `${itens.slice(0, -1).join(", ")} e ${itens[itens.length - 1]}`);
const plural = (n, um, varios) => `${fmt.num(n)} ${n === 1 ? um : varios}`;

function renderSupervisores(d) {
  const cartoes = d.supervisores.map((s, k) => cartaoSupervisor(d, s, k + 1)).join("");
  return `<section class="pr-sups secao">${cartoes}</section>${comoSupervisores(d, d.supervisores.length + 2)}`;
}

function chipFaixa(x) {
  const cls = !x.pct ? "zero" : x.pct < 1 ? "parcial" : x.pct > 1 ? "acima" : "cheia";
  return `<span class="pr-faixa ${cls}">${x.pct ? pctFaixa(x.pct) : "0%"}</span>`;
}

function textoProxima(x) {
  const p = x.proxima;
  if (!p) return "";
  const falta = x.id === "faturamento" ? fmt.moeda(p.falta) : plural(p.falta, "cliente", "clientes");
  return `<small>faltam ${falta} para ${pctFaixa(p.min)}</small>`;
}

function linhaIndicador(x) {
  const f = FORMATO[x.id];
  const meta = x.sem_meta
    ? `<span class="fraco" data-tt="${esc("<div class='tt-t'>Sem meta</div>Sem meta no mês, a parcela fica em R$ 0. As metas ficam em Premiações › Configurar.")}">sem meta</span>`
    : x.ajustada
      ? `<span data-tt="${esc(`<div class='tt-t'>Meta trocada neste mês</div>Sem a troca, seria ${x.id === "faturamento" || x.id === "positivacao" ? "a soma das metas dos vendedores" : "a meta de todo mês"}: ${x.meta_auto == null ? "sem meta" : f(x.meta_auto)}`)}">${f(x.meta)} <small class="pr-aj">ajustada</small></span>`
      : f(x.meta);
  const cor = !x.pct ? "var(--ruim-forte)" : x.pct < 1 ? "var(--atencao-forte)" : "var(--ok-forte)";
  const largura = Math.max(0, Math.min(1, x.alcance || 0)) * 100;
  const alcance = x.alcance == null ? `<span class="fraco">—</span>`
    : `<span class="pct-cel"><span class="mini"><i style="--c:${cor};width:0" data-largura="${largura}%"></i></span><b>${pctBaixo(x.alcance)}</b></span>${textoProxima(x)}`;
  const sub = x.so_trava ? "não tem peso: só move a trava e o bônus" : `peso ${pctFaixa(x.peso)} · ${fmt.moeda2(x.referencia)}`;
  return `<tr>
    <td class="esq"><b>${esc(x.titulo)}</b><small>${sub}</small></td>
    <td>${f(x.realizado)}</td>
    <td>${meta}</td>
    <td class="pr-alc">${alcance}</td>
    <td class="centro">${x.so_trava ? "—" : chipFaixa(x)}</td>
    <td class="pr-pontos">${x.so_trava ? "—" : fmt.moeda2(x.parcela)}</td></tr>`;
}

function contaSupervisor(d, s) {
  const t = s.trava, b = s.bonus, dv = s.devolucao, ad = s.adicional;
  const passo = (rotulo, efeito, valor, cls = "") => `<div class="passo ${cls}"><span>${rotulo}</span><em>${efeito}</em><b>${valor}</b></div>`;
  const alc = t.alcance == null ? "sem meta de faturamento" : `faturamento a ${pctBaixo(t.alcance)} da meta`;
  const trava = t.pct >= 1 ? "mantém 100%" : t.pct > 0 ? `paga ${pctFaixa(t.pct)}` : "zera o prêmio";
  const bonus = b.pct ? `+${pctFaixa(b.pct)}` : t.pct <= 0 ? "—" : "só acima de 100%";
  const vencido = dv.indice == null ? "vencido sem vendas no mês" : `vencido em ${fmt.pct(dv.indice, 2)} das vendas`;
  const mantido = dv.pct >= 1 ? "sem desconto" : `mantém ${pctFaixa(dv.pct)}`;
  let adicional = "";
  if (ad) {
    const limite = fmt.pct(ad.limite, 2);
    const efeito = ad.pago ? `até ${limite}: paga` : { trava: "a trava zerou", sem_dados: "sem dados", acima: `acima de ${limite}` }[ad.motivo] || "não paga";
    const indice = ad.indice == null ? "sem dados" : `em ${fmt.pct(ad.indice, 2)}`;
    adicional = passo(`Prêmio da inadimplência · ${indice}`, efeito, `+ ${fmt.moeda2(ad.valor)}`, ad.pago ? "" : "zero");
  }
  return `<div class="pr-conta">
    <h4>A conta</h4>
    ${passo("Parcelas conquistadas", "", fmt.moeda2(s.conquistado))}
    ${passo(`Trava · ${alc}`, trava, fmt.moeda2(t.valor), t.pct <= 0 ? "zero" : "")}
    ${passo("Bônus de superação", bonus, fmt.moeda2(b.total))}
    ${passo(`Desconto · ${vencido}`, mantido, fmt.moeda2(dv.total))}
    ${adicional}
    ${passo("A receber", "", fmt.moeda2(s.premio), "total")}
  </div>`;
}

function listaClientes(d, s) {
  const novos = s.clientes.novos, reat = s.clientes.reativacoes;
  const linhasNovos = novos.map((c) => `<tr><td class="esq">${esc(c.nome)}${c.inativo ? ' <small class="pr-aj">inativo hoje</small>' : ""}</td>
      <td class="esq">${esc(c.cidade || "—")}</td><td class="esq">${esc(c.vendedor)}</td>
      <td>${fmt.data(c.cadastro)}</td><td>${fmt.data(c.compra)}</td></tr>`).join("");
  const linhasReat = reat.map((c) => `<tr><td class="esq">${esc(c.nome)}</td>
      <td class="esq">${esc(c.cidade || "—")}</td><td class="esq">${esc(c.vendedor)}</td>
      <td${c.antes_das_vendas ? ` data-tt="${esc("<div class='tt-t'>Pelo título de venda</div>Antes das vendas do painel, a última compra é a do último título de venda do ERP.")}"` : ""}>${fmt.data(c.anterior)}</td>
      <td>${fmt.data(c.data)}</td><td>${plural(c.dias, "dia", "dias")}</td></tr>`).join("");
  return `<div class="pr-clientes">
    <div>
      <h4 class="pr-det-tit">Clientes novos <small class="fraco">${plural(novos.length, "cadastrado e com compra no mês", "cadastrados e com compra no mês")}</small></h4>
      <div class="tabela-rolagem pr-vend-rolagem"><table class="dados">
        <thead><tr><th>Cliente</th><th>Cidade</th><th>Vendedor</th><th>Cadastro</th><th>1ª compra</th></tr></thead>
        <tbody>${linhasNovos || `<tr><td class="esq" colspan="5">Nenhum cliente cadastrado e com compra no mês.</td></tr>`}</tbody>
      </table></div>
    </div>
    <div>
      <h4 class="pr-det-tit">Reativações <small class="fraco">${plural(reat.length, "cliente", "clientes")} com compra depois de ${plural(d.dias_sem_compra, "dia", "dias")} ou mais sem comprar</small></h4>
      <div class="tabela-rolagem pr-vend-rolagem"><table class="dados">
        <thead><tr><th>Cliente</th><th>Cidade</th><th>Vendedor</th><th>Compra anterior</th><th>Voltou em</th><th>Sem comprar</th></tr></thead>
        <tbody>${linhasReat || `<tr><td class="esq" colspan="6">Nenhuma reativação no mês.</td></tr>`}</tbody>
      </table></div>
    </div>
  </div>`;
}

function cartaoSupervisor(d, s, i) {
  const c = s.contas;
  const id = `sup-${s.id}`;
  const aberto = estado.abertos.has(id);
  const contas = [
    ["Vendas do mês", fmt.moeda2(c.vendas)],
    ["− Devoluções que descontam na meta", fmt.moeda2(c.devolucoes)],
    ["= Faturamento líquido", fmt.moeda2(c.liquido)],
    ...(s.usa_mix ? [["Líquido sem mussarela (mix)", `${fmt.moeda2(c.liquido_mix)} · ${fmt.pct(c.pct_mix)}`]] : []),
    ["Vencido: devoluções", fmt.moeda2(c.dev_vencido)],
    ["Vencido: brindes", d.sem_brindes ? "ainda sem dados" : fmt.moeda2(c.brindes_vencido)],
    ["Vencido ÷ vendas", fmt.pct(c.indice_vencido, 2)],
    ...(s.usa_inadimplencia ? [
      [`Faturamento líquido de ${esc(d.janela.rotulo)}`, fmt.moeda2(c.liquido_6m)],
      [`Em aberto, vencido até ${fmt.data(d.corte_vencimento)}`, fmt.moeda2(c.inadimplente)],
      ["Inadimplência", d.sem_credito ? "ainda sem dados" : fmt.pct(c.indice_inadimplencia, 2)]] : []),
  ];
  const vendedores = s.vendedores.map((v) => `<tr>
      <td class="esq">${esc(v.nome)}</td><td>${fmt.moeda(v.liquido)}</td>${s.usa_mix ? `<td>${fmt.pct(v.pct_mix)}</td>` : ""}
      <td>${fmt.num(v.positivacao)}</td><td>${fmt.num(v.novos)}</td><td>${fmt.num(v.reativacoes)}</td>
      <td>${fmt.moeda(v.vencido)}</td>${s.usa_inadimplencia ? `<td>${fmt.moeda(v.inadimplente)}</td>` : ""}</tr>`).join("");
  const colunas = 6 + (s.usa_mix ? 1 : 0) + (s.usa_inadimplencia ? 1 : 0);
  const fracao = s.variavel ? s.premio / s.variavel : 0;
  return `
  <article class="cartao pr-sup entra" style="--i:${i}">
    <div class="pr-sup-cab">
      <div><span class="pr-estado">${esc(s.estado)}</span><h3>${esc(s.nome)}</h3>
        <small>Variável de ${fmt.moeda2(s.variavel)} · ${esc(d.mes.rotulo)}</small></div>
      <div class="pr-sup-valor">${seloSituacao(d)}<b data-contar="${s.premio}" data-fmt="moeda2">${fmt.moeda2(0)}</b>
        <small>${fmt.pct(fracao, 1)} do variável</small></div>
    </div>
    <div class="pr-sup-barra"><i style="width:0" data-largura="${Math.min(1, Math.max(0, fracao)) * 100}%"></i></div>
    <div class="pr-sup-corpo">
      <div class="tabela-rolagem pr-ind-rolagem">
        <table class="dados pr-ind">
          <thead><tr><th>Indicador</th><th>Realizado</th><th>Meta</th><th>Alcance</th><th>Faixa</th><th>Parcela</th></tr></thead>
          <tbody>${s.indicadores.map(linhaIndicador).join("")}</tbody>
          <tfoot><tr><td class="esq" colspan="5">Parcelas conquistadas</td><td class="pr-pontos">${fmt.moeda2(s.conquistado)}</td></tr></tfoot>
        </table>
      </div>
      ${contaSupervisor(d, s)}
    </div>
    <div class="pr-sup-acoes">
      <button class="btn" type="button" data-abrir="${id}" data-rotulo="Ver as contas" aria-expanded="${aberto}">${icone("recibo")}<span class="rot">${aberto ? "Esconder" : "Ver as contas"}</span></button>
    </div>
    <div class="pr-det" id="p-det-${id}"${aberto ? "" : " hidden"}>
      <div class="pr-det-topo">
        <div class="pr-contas">${contas.map(([a, b]) => `<div class="linha-r"><span>${a}</span><b>${b}</b></div>`).join("")}</div>
        <div class="tabela-rolagem pr-vend-rolagem">
          <table class="dados">
            <thead><tr><th>Carteira de</th><th>Líquido</th>${s.usa_mix ? "<th>Mix</th>" : ""}<th>Positivação</th><th>Novos</th>
              <th>Reativações</th><th>Vencido</th>${s.usa_inadimplencia ? "<th>Inadimplente</th>" : ""}</tr></thead>
            <tbody>${vendedores || `<tr><td class="esq" colspan="${colunas}">Nenhum movimento na carteira.</td></tr>`}</tbody>
          </table>
        </div>
      </div>
      ${listaClientes(d, s)}
    </div>
  </article>`;
}

function textoEscala(faixas) {
  return faixas.map((f) => `a partir de ${pctFaixa(f.min)} da meta, ${pctFaixa(f.pct)}`).join("; ");
}

// As faixas de cada indicador usado (bi/premiacoes.py ESCALA), um item por linha; os que têm as mesmas faixas saem
// juntos ("positivação, novos e reativação: ...").
const ESCALA_DO_INDICADOR = { faturamento: "escala_faturamento", mix: "escala_faturamento", positivacao: "escala_positivacao",
  novos: "escala_novos", reativacao: "escala_reativacao" };
const NOME_NAS_FAIXAS = { faturamento: "faturamento", mix: "mix", positivacao: "positivação", novos: "novos",
  reativacao: "reativação" };
function textoFaixas(e, usados) {
  const grupos = [];
  for (const [k] of usados) {
    const texto = textoEscala(e[ESCALA_DO_INDICADOR[k]] || []);
    const g = grupos.find((x) => x.texto === texto);
    if (g) g.nomes.push(NOME_NAS_FAIXAS[k]); else grupos.push({ texto, nomes: [NOME_NAS_FAIXAS[k]] });
  }
  return grupos.map((g) => {
    const nomes = emLista(g.nomes);
    return `<li><b>${nomes.charAt(0).toUpperCase() + nomes.slice(1)}:</b> ${g.texto}.</li>`;
  }).join("");
}

function comoSupervisores(d, i) {
  const e = d.escalas;
  const sups = d.supervisores;
  const titulos = [["faturamento", "Faturamento líquido"], ["mix", "Mix (exceto mussarela)"], ["positivacao", "Positivação"],
    ["novos", "Ativação de clientes novos"], ["reativacao", "Reativação de clientes"]];
  const usados = titulos.filter(([k]) => sups.some((s) => s.indicadores.some((x) => x.id === k && !x.so_trava)));
  const celula = (s, k) => {
    const x = s.indicadores.find((y) => y.id === k);
    return x && !x.so_trava ? `${pctFaixa(x.peso)} = ${fmt.moeda2(x.referencia)}` : "—";
  };
  const pesos = `<div class="tabela-rolagem"><table class="dados pr-pesos">
      <thead><tr><th>Indicador</th>${sups.map((s) => `<th>${esc(s.nome)} (${esc(s.estado)})</th>`).join("")}</tr></thead>
      <tbody>${usados.map(([k, t]) => `<tr><td class="esq">${t}</td>${sups.map((s) => `<td>${celula(s, k)}</td>`).join("")}</tr>`).join("")}</tbody>
      <tfoot><tr><td class="esq">Variável</td>${sups.map((s) => `<td>${fmt.moeda2(s.variavel)}</td>`).join("")}</tr></tfoot>
    </table></div>`;
  const motivosMeta = d.motivos_meta.map((m) => esc(motivoDaMeta(m.nome)));
  const vencido = d.motivos_vencido.map((m) => `"${esc(nomeLegivel(m.nome))}"`);
  const mussarela = d.produtos_fora_mix.map((p) => esc(nomeLegivel(p.nome)));
  const devolucao = [...e.devolucao.faixas.map((f) => `até ${fmt.pct(f.ate, 1)}, ${f.pct >= 1 ? "sem desconto" : `mantém ${pctFaixa(f.pct)}`}`),
    `acima disso, mantém ${pctFaixa(e.devolucao.acima)}`].join("; ");
  const comAdicional = sups.filter((s) => s.adicional);
  const adicional = comAdicional.map((s) => `<li><b>Prêmio da inadimplência (${esc(s.nome)}):</b> ${fmt.moeda2(s.adicional.valor_regra)}
      com a inadimplência em até ${fmt.pct(s.adicional.limite, 2)}: títulos de venda a cliente emitidos de ${esc(d.janela.rotulo)},
      vencidos há ${d.dias_atraso} dias ou mais (até ${fmt.data(d.corte_vencimento)}) e ainda em aberto na data dos dados, ÷ o
      faturamento líquido desses 6 meses. Entra depois de todos os passos, fora da trava, do bônus e do desconto, e não é
      pago quando a trava zera o prêmio. Conta o que está em aberto hoje: o mês fechado muda quando um cliente paga depois.</li>`).join("");
  return `
  <section class="cartao secao entra metodo" style="--i:${i}">
    <details>
      <summary>
        <h3>${icone("info")}Como a premiação dos supervisores é calculada</h3>
        <span class="sub">Os regulamentos dos supervisores, com as regras em vigor em Premiações › Configurar</span>
      </summary>
      <div class="metodo-corpo">
        <ol class="metodo-passos">
          <li><b>Carteira de hoje:</b> entram os clientes cujo vendedor no cadastro é do estado (pelas Configurações das
            metas ou pelo supervisor no ERP). Terceiros, o Edir e contas internas ficam fora. Só vendas, devoluções e
            brindes de cliente (sem funcionário, fornecedor ou produtor), sem os produtos que ficam fora das metas. Os
            supervisores do mesmo estado usam os mesmos números.</li>
          <li><b>Parcelas:</b> cada indicador tem um peso; a parcela de referência é o peso × o variável:${pesos}</li>
          <li><b>Faturamento líquido:</b> vendas do mês − as devoluções que descontam na meta (${emLista(motivosMeta)}${d.canceladas_descontam ? ", com as canceladas" : ", sem as canceladas"}),
            como na página de Metas. Brindes não descontam, porque a meta também não desconta. Meta: a soma das METAS
            FATURAMENTO dos vendedores do estado no mês, ou o valor trocado em Configurar.</li>
          ${usados.some(([k]) => k === "mix") ? `<li><b>Mix (exceto mussarela):</b> o faturamento líquido sem ${emLista(mussarela)}
            ÷ o faturamento líquido, comparado com a meta do mix.</li>` : ""}
          <li><b>Positivação:</b> clientes da carteira com venda no mês, sobre a soma das METAS CLIENTE dos vendedores do
            estado (ou o valor trocado).</li>
          <li><b>Ativação de clientes novos:</b> clientes da carteira com cadastro no ERP dentro do mês e que já
            compraram no mesmo mês. Quem é cadastrado no fim do mês e só compra no seguinte não conta.</li>
          <li><b>Reativação de clientes:</b> clientes da carteira com uma compra no mês feita depois de
            ${plural(d.dias_sem_compra, "dia", "dias")} ou mais sem comprar, contados da compra anterior até essa. Só
            conta quem já tinha comprado: as vendas do painel começam em ${fmt.data(d.inicio_dados).slice(3)}; para quem não
            comprou desde então, a compra anterior é a do último título de venda do ERP. Quem nunca comprou não conta. Cada
            cliente conta uma vez no mês.</li>
          <li><b>Faixas</b> (sem interpolação; abaixo da primeira faixa, a parcela fica em R$ 0). As faixas e as metas
            de novos e de reativação ficam em Configurar.
            <ul class="metodo-passos metodo-sub">${textoFaixas(e, usados)}</ul></li>
          <li><b>Trava</b> pelo % da meta de faturamento, sobre a soma das parcelas: ${e.trava.map((f) => `a partir de ${pctFaixa(f.min)}, paga ${pctFaixa(f.pct)}`).join("; ")};
            abaixo de ${pctFaixa(e.trava[0].min)}, nada.</li>
          <li><b>Bônus de superação</b>, só com o faturamento acima de 100% da meta, sobre o valor depois da trava:
            ${e.bonus.map((f) => `a partir de ${pctFaixa(f.min)}${f.min <= 1 ? " (acima de 100%)" : ""}, +${pctFaixa(f.pct)}`).join("; ")}.</li>
          <li><b>Desconto pelo vencido</b>, por último: devoluções não canceladas e brindes com motivo ${emLista(vencido)}
            ÷ as vendas do mês. ${devolucao.charAt(0).toUpperCase() + devolucao.slice(1)}.</li>
          ${adicional}
        </ol>
        <h4>Exemplo do regulamento</h4>
        <ul class="metodo-passos">
          <li>Parcelas de R$ 6.000 (100% de todas), faturamento a 105% da meta e vencido em 0,7%: a trava mantém R$ 6.000,
            o bônus de 2% leva a R$ 6.120 e o desconto (mantém 95%) deixa R$ 5.814.</li>
        </ul>
        <h4>Bom saber</h4>
        <ul class="metodo-passos">
          <li>Com faixas que pagam mais de 100% da parcela (no padrão, 150% a partir de 120% da meta), as parcelas
            conquistadas podem passar do variável.</li>
          <li>Enquanto o mês está em andamento, o prêmio aparece como previsto.</li>
          <li>As regras valem para todos os meses: mudar uma regra em Configurar recalcula também os meses que já passaram.</li>
        </ul>
      </div>
    </details>
  </section>`;
}

// ---------- comissão ----------
const desconto = (v) => (v ? `− ${fmt.moeda2(v)}` : "—");
const valorOuTraco = (v) => (v ? fmt.moeda2(v) : "—");
const pctComissao = (v) => (v == null ? "—" : fmt.pct(v, 2));

// "BRINDE - DANIFICADO NO CLIENTE" -> "Danificado no cliente"
function motivoCurto(nome) {
  const s = nome.replace(/^BRINDE\s*-\s*/i, "").toLowerCase();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

// Para os cartões e a imagem: "danificados e vencidos" no padrão; com outros motivos, os códigos.
function rotuloBrindes(motivos) {
  if (!motivos.length) return "(nenhum motivo)";
  const tipo = (m) => (!/^BRINDE/i.test(m.nome) ? "outros" : /DANIFICADO/i.test(m.nome) ? "danificados"
    : /VENCIDO/i.test(m.nome) ? "vencidos" : "outros");
  const tipos = new Set(motivos.map(tipo));
  return tipos.has("outros") ? `dos motivos ${motivos.map((m) => m.id).join(", ")}` : [...tipos].join(" e ");
}

function renderComissao(d) {
  const t = d.total;
  const terc = d.terceirizados; // null: o acesso não vê todos os vendedores (o resumo soma todos os terceirizados)
  const f = d.filtros || {};
  const comRota = f.rota != null;
  if (f.terceirizado || !veQuadro(d, "vendedores")) { // um terceirizado ou PJ no filtro, ou só esse quadro: só o resumo
    return `${terc ? tabelaTerceirizados(d, 1) : `<section class="cartao secao vazio entra" style="--i:1">${icone("moeda")}<p>Nada para mostrar na aba Comissão em ${esc(d.mes.rotulo)}.</p></section>`}${comoComissao(d, 2)}`;
  }
  if (!d.vendedores.length) {
    const msg = f.rotulo ? `Nada de comissão com o filtro escolhido (${esc(f.rotulo)}) em ${esc(d.mes.rotulo)}.`
      : `Nenhum vendedor das equipes BA e ES do seu acesso vendeu em ${esc(d.mes.rotulo)}.`;
    return `<section class="cartao secao vazio entra" style="--i:1">${icone("moeda")}<p>${msg}</p></section>
      ${terc ? tabelaTerceirizados(d, 2) : ""}
      ${comoComissao(d, 3)}`;
  }
  const brindes = rotuloBrindes(d.motivos_brindes);
  const nomesRotas = f.escolhidos?.rotas || [];
  const daRota = nomesRotas.length === 1 ? `, só os clientes da rota ${esc(nomesRotas[0])}`
    : `, só os clientes de ${nomesRotas.length} rotas`;
  const aPagar = kpi({
    i: 1, cor: "var(--ok-forte)", ic: "moeda", rotulo: "Comissão a pagar", valor: fmt.moeda2(0), contar: t.a_pagar,
    extra: seloSituacao(d),
    meta: `<b>${t.vendedores}</b> vendedor${t.vendedores === 1 ? "" : "es"} das equipes BA e ES em ${esc(d.mes.rotulo)}${comRota ? daRota : ""}`,
    rodape: d.por_estado.map((e) => [`${e.estado} · ${e.vendedores} vendedor${e.vendedores === 1 ? "" : "es"}`, fmt.moeda2(e.a_pagar)]),
  });
  const vendas = kpi({
    i: 2, cor: "var(--s-fat)", ic: "recibo", rotulo: "Comissão das vendas", valor: fmt.moeda2(0), contar: t.comissao_vendas,
    meta: `sobre <b>${fmt.moeda(t.vendido)}</b> vendidos a clientes (${pctComissao(t.pct)} em média)`,
    rodape: [["+ como promotor", comRota ? "fora, com a rota" : d.sem_comissao_promotores ? "…" : fmt.moeda2(t.comissao_promotor || 0)],
      ["como o ERP gravou em cada venda", ""]],
  });
  const devolucoes = kpi({
    i: 3, cor: "var(--ruim-forte)", ic: "devolucao", rotulo: "Desconto das devoluções", valor: fmt.moeda2(0), contar: t.desc_devolucoes,
    meta: `de <b>${fmt.moeda(t.devolvido)}</b> devolvidos (todos os motivos)`,
    rodape: [["× o % de hoje da tabela", ""]],
  });
  const descBrindes = kpi({
    i: 4, cor: "var(--atencao-forte)", ic: "caixa", rotulo: "Desconto dos brindes", valor: fmt.moeda2(0), contar: t.desc_brindes,
    meta: d.sem_brindes ? "os brindes ainda não chegaram do computador da empresa" : `de <b>${fmt.moeda(t.brindes)}</b> em brindes ${esc(brindes)}`,
    rodape: d.motivos_brindes.slice(0, 4).map((m) => [`${m.id} · ${esc(motivoCurto(m.nome))}`, ""]),
  });
  const venderam = terc ? terc.vendedores.filter((v) => v.vendeu).length : 0;
  const terceirizados = !terc ? "" : kpi({
    i: 5, cor: "var(--s-mus)", ic: "pessoas", rotulo: "Terceirizados e PJ", valor: fmt.moeda2(0), contar: terc.total.comissao,
    meta: `um total só, sobre <b>${fmt.moeda(terc.total.vendido)}</b> vendidos por ${venderam} vendedor${venderam === 1 ? "" : "es"}`,
    rodape: [["sem desconto de devoluções e brindes", ""], ["à parte do a pagar dos vendedores", ""]],
  });
  return `<section class="kpis secao ${terc ? "n5" : "n4"} pr-kpis">${aPagar}${vendas}${devolucoes}${descBrindes}${terceirizados}</section>
    ${tabelaComissao(d, 6, brindes)}
    ${veQuadro(d, "produtos") ? detalheComissao(d, 7) : ""}
    ${terc ? tabelaTerceirizados(d, 8) : ""}
    ${comoComissao(d, 9)}`;
}

// "1.004,30 kg" e "7.146 un": kg com duas casas; unidade sem casa quando é inteira.
function quantidade(v, unidade) {
  if (v == null) return "—";
  const kg = /^KG/i.test(unidade || "");
  const casas = kg || Math.abs(v - Math.round(v)) > 1e-6 ? 2 : 0;
  const n = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas }).format(v);
  return `${n}<small class="fraco"> ${kg ? "kg" : "un"}</small>`;
}

// Terceirizados e PJ: um total só, com o resumo por produto (a aba RESUMO COMISSÃO da planilha do RH), sem desconto.
function tabelaTerceirizados(d, i) {
  const terc = d.terceirizados;
  const t = terc.total;
  const nomes = terc.vendedores.map((v) => esc(v.nome)).join(", ");
  const linhas = terc.produtos.map((p, k) => `<tr style="--i:${k}">
      <td class="rotulo">${esc(p.nome)}</td>
      <td>${quantidade(p.quantidade, p.unidade)}</td>
      <td>${fmt.moeda2(p.vendido)}</td>
      <td>${fmt.moeda2(p.preco_medio)}</td>
      <td>${p.devolvida ? quantidade(p.devolvida, p.unidade) : "—"}</td>
      <td>${fmt.moeda2(p.comissao)}</td>
      <td class="total">${fmt.moeda2(p.por_unidade)}</td></tr>`).join("");
  const corpo = `
    <div class="relatorio-cab">
      <img src="/img/logo-maisvida.png" alt="Mais Vida">
      <div>
        <div class="rt">${esc(comFiltro(d, `Comissão dos terceirizados e PJ · ${d.mes.rotulo}`))}</div>
        <div class="rs">${d.situacao === "final" ? "Mês fechado" : "Prevista (mês em andamento)"} · dados até ${fmt.semana(d.data_ref)}, ${fmt.data(d.data_ref)}</div>
      </div>
      <div class="rl"><span>Comissão: a gravada no ERP em cada venda</span><span>Sem desconto de devoluções e brindes</span></div>
    </div>
    <table class="relatorio-tabela pr-tabela pr-com pr-terc">
      <thead><tr><th>Produto</th><th>Quantidade</th><th>Vendido</th><th>Preço médio</th><th>Devolvida</th><th>Comissão</th>
        <th class="total">Comissão por unidade</th></tr></thead>
      <tbody>${linhas || `<tr><td class="rotulo" colspan="7">${d.filtros?.rotulo ? `Nenhuma venda dos terceirizados e PJ com o filtro escolhido em ${esc(d.mes.rotulo)}.` : `Nenhum dos terceirizados e PJ vendeu em ${esc(d.mes.rotulo)}.`}</td></tr>`}</tbody>
      <tfoot><tr><td class="rotulo">Total · ${t.produtos} produto${t.produtos === 1 ? "" : "s"}</td><td></td><td>${fmt.moeda2(t.vendido)}</td>
        <td></td><td></td><td>${fmt.moeda2(t.comissao)}</td><td class="total"></td></tr></tfoot>
    </table>`;
  const arquivo = `comissao-terceirizados-${d.mes.valor}${sufixoArquivo(d)}`;
  return `
  <section class="cartao secao entra" style="--i:${i}">
    <div class="cartao-cab">
      <div><h3>${icone("pessoas")}Terceirizados e PJ</h3>
        <p class="sub">Um total só, por produto: a comissão que o ERP gravou nas vendas a cliente deles, sem desconto · comissão por unidade = comissão ÷ (quantidade − devolvida) · entram ${nomes || "ninguém (escolha em Configurar)"}</p></div>
      <div class="acoes-relatorio">
        <button class="btn" data-captura="copiar" data-arquivo="${arquivo}" title="Copia a tabela como imagem para colar no WhatsApp">${icone("disco")}Copiar imagem</button>
        <button class="btn icone" data-captura="baixar" data-arquivo="${arquivo}" title="Baixar a tabela como imagem (PNG)">${icone("abaixo")}</button>
      </div>
    </div>
    <div class="tabela-rolagem relatorio-rolagem"><div class="relatorio">${corpo}</div></div>
  </section>`;
}

function tabelaComissao(d, i, brindes) {
  const t = d.total;
  const comRota = d.filtros?.rota != null;
  // Com duas ou mais rotas, o título só diz quantas: os nomes vão no cabeçalho da imagem (até 4 e "mais N").
  const rotas = d.filtros?.escolhidos?.rotas || [];
  const nomesRotas = rotas.length > 4 ? `${rotas.slice(0, 4).join(", ")} e mais ${rotas.length - 4}` : rotas.join(", ");
  const daRota = rotas.length > 1 ? "Só os clientes das rotas escolhidas" : "Só os clientes da rota";
  const promotor = (v) => (d.sem_comissao_promotores ? "…" : valorOuTraco(v.comissao_promotor));
  const porProduto = veQuadro(d, "produtos"); // o clique na linha abre a Comissão por produto
  const linhas = d.vendedores.map((v, k) => `<tr style="--i:${k}"${porProduto ? ` data-vendedor="${v.id}" title="Ver a comissão por produto"` : ""}>
      <td class="rotulo">${esc(v.nome)}</td>
      <td class="centro">${esc(v.estado)}</td>
      <td>${fmt.moeda2(v.vendido)}</td>
      <td>${fmt.moeda2(v.comissao_vendas)}</td>
      <td>${pctComissao(v.pct)}</td>
      <td>${promotor(v)}</td>
      <td>${valorOuTraco(v.devolvido)}</td>
      <td class="pr-desc">${desconto(v.desc_devolucoes)}</td>
      <td>${d.sem_brindes ? "…" : valorOuTraco(v.brindes)}</td>
      <td class="pr-desc">${desconto(v.desc_brindes)}</td>
      <td class="total${v.a_pagar < 0 ? " pr-neg" : ""}">${fmt.moeda2(v.a_pagar)}</td></tr>`).join("");
  const corpo = `
    <div class="relatorio-cab">
      <img src="/img/logo-maisvida.png" alt="Mais Vida">
      <div>
        <div class="rt">${esc(comFiltro(d, `Comissão dos vendedores · ${d.mes.rotulo}`))}</div>
        <div class="rs">${d.situacao === "final" ? "Mês fechado" : "Prevista (mês em andamento)"} · dados até ${fmt.semana(d.data_ref)}, ${fmt.data(d.data_ref)}</div>
      </div>
      <div class="rl"><span>Vendas e promotor: o % gravado no ERP</span><span>Descontos: devoluções e brindes ${esc(brindes)}</span>${comRota ? `${rotas.length > 1 ? `<span>Rotas: ${esc(nomesRotas)}</span>` : ""}<span>${daRota}, sem a comissão como promotor</span>` : ""}</div>
    </div>
    <table class="relatorio-tabela pr-tabela pr-com">
      <thead><tr><th>Vendedor</th><th>Estado</th><th>Vendido</th><th>Comissão das vendas</th><th>% médio</th>
        <th>Como promotor</th><th>Devolvido</th><th>− Comissão</th><th>Brindes</th><th>− Comissão</th><th class="total">A pagar</th></tr></thead>
      <tbody>${linhas}</tbody>
      <tfoot><tr><td class="rotulo">Total</td><td class="centro">${t.vendedores}</td><td>${fmt.moeda2(t.vendido)}</td>
        <td>${fmt.moeda2(t.comissao_vendas)}</td><td>${pctComissao(t.pct)}</td><td>${promotor(t)}</td><td>${valorOuTraco(t.devolvido)}</td>
        <td class="pr-desc">${desconto(t.desc_devolucoes)}</td><td>${d.sem_brindes ? "…" : valorOuTraco(t.brindes)}</td>
        <td class="pr-desc">${desconto(t.desc_brindes)}</td><td class="total${t.a_pagar < 0 ? " pr-neg" : ""}">${fmt.moeda2(t.a_pagar)}</td></tr></tfoot>
    </table>`;
  const arquivo = `comissao-vendedores-${d.mes.valor}${sufixoArquivo(d)}`;
  return `
  <section class="cartao secao entra" style="--i:${i}">
    <div class="cartao-cab">
      <div><h3>${icone("moeda")}Comissão dos vendedores</h3>
        <p class="sub">${comRota ? `${daRota}: comissão das vendas a eles` : "Comissão das vendas a clientes + como promotor"} − devoluções − brindes ${esc(brindes)}${porProduto ? " · clique num vendedor para ver por produto" : ""}</p></div>
      <div class="acoes-relatorio">
        <button class="btn" data-captura="copiar" data-arquivo="${arquivo}" title="Copia a tabela como imagem para colar no WhatsApp">${icone("disco")}Copiar imagem</button>
        <button class="btn icone" data-captura="baixar" data-arquivo="${arquivo}" title="Baixar a tabela como imagem (PNG)">${icone("abaixo")}</button>
      </div>
    </div>
    <div class="tabela-rolagem relatorio-rolagem"><div class="relatorio">${corpo}</div></div>
  </section>`;
}

function trocarVendedor(id) {
  const d = estado.dados;
  if (!d || d.aba !== "comissao") return;
  estado.vendedor = id;
  const sec = document.getElementById("p-com-det");
  if (!sec) return;
  sec.outerHTML = detalheComissao(d, 0, false);
  ligarTooltips(document.getElementById("p-com-det"));
}

function detalheComissao(d, i, entrar = true) {
  const v = d.vendedores.find((x) => x.id === estado.vendedor) || d.vendedores[0];
  const opcoes = d.vendedores.map((x) => `<option value="${x.id}"${x.id === v.id ? " selected" : ""}>${esc(x.nome)} (${esc(x.estado)})</option>`).join("");
  const linhas = v.produtos.map((p) => {
    const tabela = p.sem_pct
      ? `<span class="pr-sem-pct" data-tt="${esc("<div class='tt-t'>Sem % na tabela</div>O vendedor não tem % de comissão para este produto na tabela do ERP: a devolução e o brinde não descontam.")}">sem % na tabela</span>`
      : pctComissao(p.pct_tabela);
    return `<tr>
      <td class="esq">${esc(p.nome)} <small class="fraco">${p.id}</small></td>
      <td>${valorOuTraco(p.vendido)}</td>
      <td>${p.vendido ? pctComissao(p.pct) : "—"}</td>
      <td>${valorOuTraco(p.comissao)}</td>
      <td>${valorOuTraco(p.devolvido)}</td>
      <td>${valorOuTraco(p.brindes)}</td>
      <td>${tabela}</td>
      <td class="pr-desc">${desconto(p.desc_devolucoes + p.desc_brindes)}</td>
      <td class="total${p.liquido < -0.005 ? " pr-neg" : ""}">${fmt.moeda2(p.liquido)}</td></tr>`;
  }).join("");
  // As vendas dele (só a tabela por produto) e, à parte, como promotor: o "A pagar" soma os dois líquidos.
  const soma = (lista, f) => lista.reduce((s, x) => s + f(x), 0);
  const vendas = {
    devolvido: soma(v.produtos, (p) => p.devolvido), brindes: soma(v.produtos, (p) => p.brindes),
    desc: soma(v.produtos, (p) => p.desc_devolucoes + p.desc_brindes), liquido: soma(v.produtos, (p) => p.liquido),
  };
  const promotores = v.promotores || [];
  const liqPromotor = soma(promotores, (p) => p.liquido);
  const neg = (x) => (x < -0.005 ? " pr-neg" : "");
  const linhasPromotor = promotores.map((p) => `<tr>
      <td class="esq">${esc(p.nome)}${p.sem_pct ? ` <span class="pr-sem-pct" data-tt="${esc(`<div class='tt-t'>Sem % na tabela</div>${fmt.moeda2(p.sem_pct)} em devoluções e brindes de produtos sem % de comissão do promotor na tabela do ERP não descontam.`)}">sem % na tabela</span>` : ""}</td>
      <td>${valorOuTraco(p.vendido)}</td>
      <td>${p.vendido ? pctComissao(p.pct) : "—"}</td>
      <td>${valorOuTraco(p.comissao)}</td>
      <td>${valorOuTraco(p.devolvido)}</td>
      <td>${valorOuTraco(p.brindes)}</td>
      <td class="pr-desc">${desconto(p.desc_devolucoes + p.desc_brindes)}</td>
      <td class="total${neg(p.liquido)}">${fmt.moeda2(p.liquido)}</td></tr>`).join("");
  const blocoPromotor = !promotores.length ? "" : `
    <h4 class="pr-det-tit">${icone("pessoas")}Como promotor <small class="fraco">o valor de cada item × o % do promotor ligado a ${esc(v.nome)} (clientes passados à central, promotora), nas vendas de outro vendedor; descontos × o % de hoje do promotor</small></h4>
    <div class="tabela-rolagem">
      <table class="dados pr-com-prod">
        <thead><tr><th>Promotor no ERP</th><th>Vendido</th><th>% médio</th><th>Comissão</th><th>Devolvido</th><th>Brindes</th>
          <th>− Descontos</th><th>Líquido</th></tr></thead>
        <tbody>${linhasPromotor}</tbody>
      </table>
    </div>
    <div class="pr-conta">
      <div class="passo"><span>Vendas de ${esc(v.nome)} (líquido)</span><em></em><b class="${neg(vendas.liquido).trim()}">${fmt.moeda2(vendas.liquido)}</b></div>
      <div class="passo"><span>Como promotor (líquido)</span><em>+</em><b class="${neg(liqPromotor).trim()}">${fmt.moeda2(liqPromotor)}</b></div>
      <div class="passo total"><span>A pagar</span><em>=</em><b class="${neg(v.a_pagar).trim()}">${fmt.moeda2(v.a_pagar)}</b></div>
    </div>`;
  return `
  <section class="cartao secao${entrar ? " entra" : ""}" style="--i:${i}" id="p-com-det">
    <div class="cartao-cab">
      <div><h3>${icone("caixa")}Comissão por produto</h3>
        <p class="sub">% médio = a comissão que o ERP gravou ÷ o vendido (0% quando a venda saiu sem comissão) · % da tabela = o de hoje, usado nos descontos</p></div>
      <label class="campo" title="Vendedor"><span class="ic-campo">${icone("usuario")}</span><select id="p-com-vendedor" aria-label="Vendedor">${opcoes}</select></label>
    </div>
    <div class="tabela-rolagem">
      <table class="dados pr-com-prod">
        <thead><tr><th>Produto</th><th>Vendido</th><th>% médio</th><th>Comissão</th><th>Devolvido</th><th>Brindes</th>
          <th>% da tabela</th><th>− Descontos</th><th>Líquido</th></tr></thead>
        <tbody>${linhas || `<tr><td class="esq" colspan="9">Nenhuma venda, devolução ou brinde dele no mês.</td></tr>`}</tbody>
        <tfoot><tr><td class="esq">${promotores.length ? "Vendas" : "Total"} de ${esc(v.nome)}</td><td>${fmt.moeda2(v.vendido)}</td><td>${pctComissao(v.pct)}</td>
          <td>${fmt.moeda2(v.comissao_vendas)}</td><td>${valorOuTraco(vendas.devolvido)}</td><td>${valorOuTraco(vendas.brindes)}</td><td></td>
          <td class="pr-desc">${desconto(vendas.desc)}</td><td class="total${neg(promotores.length ? vendas.liquido : v.a_pagar)}">${fmt.moeda2(promotores.length ? vendas.liquido : v.a_pagar)}</td></tr></tfoot>
      </table>
    </div>
    ${blocoPromotor}
  </section>`;
}

function comoComissao(d, i) {
  const motivos = d.motivos_brindes.length
    ? d.motivos_brindes.map((m) => `<b>${m.id}</b> (${esc(motivoCurto(m.nome))})`).join(", ")
    : "nenhum (os brindes não descontam)";
  return `
  <section class="cartao secao entra metodo" style="--i:${i}">
    <details>
      <summary>
        <h3>${icone("info")}Como a comissão é calculada</h3>
        <span class="sub">O % de cada vendedor para cada produto vem do ERP; os descontos, das regras em Configurar</span>
      </summary>
      <div class="metodo-corpo">
        <ol class="metodo-passos">
          <li><b>Quem entra:</b> os vendedores das equipes BA e ES (pelas Configurações das metas ou pelo supervisor no
            ERP), menos os da lista Terceirizados e PJ, que vão num total à parte (veja abaixo).</li>
          <li><b>O %:</b> é do vendedor para cada produto, na tabela de comissão do ERP (vendedor × produto). Para mudar um
            %, mude no ERP.</li>
          <li><b>Comissão das vendas:</b> a que o ERP gravou em cada item de venda a cliente não cancelada: o valor do item
            × o % do vendedor para o produto no dia da venda. Mudar a tabela depois não muda o que já foi vendido; venda feita
            antes de o produto ter % na tabela fica sem comissão.</li>
          <li><b>+ Como promotor:</b> o promotor da venda serve para a comissão dividida (quem passa um cliente para a
            central continua ganhando, como "Samira - Venda Call Center", nas vendas da central a esse cliente) e para as
            promotoras. É o valor de cada item × o % do promotor gravado nele, a mesma conta do relatório de comissão do ERP
            que o RH paga. Cada promotor é ligado ao vendedor que recebe em Premiações › Configurar › Comissão (o ERP não
            tem essa ligação); promotor sem ligação não entra.</li>
          <li><b>− Devoluções:</b> todas as devoluções não canceladas do mês (todos os motivos, pela data de entrada), do
            vendedor que está na devolução, × o % de hoje da tabela para o produto; e as que têm o promotor dele, × o % de
            hoje do promotor.</li>
          <li><b>− Brindes:</b> os brindes do mês com motivo ${motivos}, × o % de hoje da tabela (do vendedor, ou do
            promotor nos brindes com o promotor dele). Os motivos ficam em Premiações › Configurar › Comissão.</li>
          <li><b>A pagar:</b> a comissão das vendas mais a de promotor, menos os dois descontos. Fica negativa quando as
            devoluções do mês passam da comissão.</li>
        </ol>
        <h4>Terceirizados e PJ</h4>
        <ul class="metodo-passos">
          <li><b>Um total só:</b> a comissão deles não é paga por vendedor; vai num total, com um resumo por produto (como a
            aba RESUMO COMISSÃO da planilha do RH). Quem entra fica em Premiações › Configurar › Comissão; quem está lá sai
            da tabela dos vendedores.</li>
          <li><b>Comissão:</b> a que o ERP gravou em cada item de venda a cliente não cancelada deles, a mesma conta das
            vendas dos vendedores. O total é a soma dela: devoluções e brindes <b>não</b> descontam.</li>
          <li><b>Devolvida e comissão por unidade:</b> a devolvida é a quantidade das devoluções não canceladas deles, de
            todos os motivos, pela data da nota; só entra na comissão por unidade = comissão ÷ (quantidade − devolvida).
            Preço médio = vendido ÷ quantidade.</li>
          <li>O resumo só aparece para quem vê todos os vendedores, porque soma todos eles. Promotor ligado a um
            terceirizado ou PJ fica fora da aba (a página avisa o valor).</li>
        </ul>
        <h4>Filtros de vendedor e de rota</h4>
        <ul class="metodo-passos">
          <li><b>Vendedores:</b> marque um ou vários. Aparecem só as linhas deles, com os mesmos números da tabela
            completa, e os totais somam só eles. Terceirizados e PJ marcados entram no resumo por produto, que soma só eles
            (marcando só eles, a aba mostra só esse resumo). O PDF e o Excel saem com o filtro.</li>
          <li><b>Rotas:</b> a área do cliente no cadastro de hoje (cliente que mudou de rota conta na rota de agora, mesmo
            nos meses que passaram). Marque uma ou várias: entram só as vendas, as devoluções e os brindes dos clientes
            delas. Com vendedores marcados, a lista mostra só as rotas em que algum deles teve movimento.</li>
          <li><b>Comissão das vendas na rota:</b> o ERP manda para o painel a comissão de cada dia por vendedor e produto,
            sem o cliente. Ela é dividida entre os clientes do dia na proporção do valor que cada um comprou. Dá o valor
            exato sempre que o % do vendedor para o produto não mudou no meio do dia. A soma das rotas fecha com o total do
            vendedor.</li>
          <li><b>Como promotor fica fora com rota no filtro:</b> o painel não recebe o cliente das vendas com promotor,
            então não dá para saber a rota delas. A página avisa quanto ficou fora.</li>
        </ul>
        <h4>Bom saber</h4>
        <ul class="metodo-passos">
          <li>Devolução ou brinde de um produto sem % na tabela do vendedor não desconta (aparece marcado em Comissão por
            produto).</li>
          <li>Só vendas, devoluções e brindes de cliente: venda a funcionário, fornecedor ou produtor não tem comissão no ERP.</li>
          <li>Enquanto o mês está em andamento, a comissão aparece como prevista.</li>
          <li>Os quadros desta aba que cada pessoa vê (Comissão dos vendedores, Comissão por produto e Terceirizados e PJ)
            são escolhidos pelo administrador em Premiações › Configurar › Acesso por usuário.</li>
        </ul>
      </div>
    </details>
  </section>`;
}
