// Página Reavaliação de Crédito: a página "Reavaliação Credito" do Power BI. Compras, pontualidade e inadimplência
// pelos títulos a receber de venda (mês e ano pela emissão, vendedor do título); limite, prazo e restante de um ou
// mais clientes (os limites somam), com as parcelas já pagas dos boletos divididos. Com um cliente, o parecer de um
// limite total novo (Indicado, com ressalvas ou Não indicado), o registro da reanálise (o limite e o prazo liberados e
// a justificativa) e as reanálises anteriores dele, e os dados do Serasa que vieram do PDF. As capas de análise de crédito
// (o botão "Capa de análise de crédito", capacredito.js) do cliente aparecem com as reanálises: as de reanálise dele e as de
// cadastro novo, quando o CNPJ dele chega do ERP. Com um ou mais clientes, a rentabilidade deles (o lucro bruto com as
// contas da página CRM). A conta, a regra do parecer,
// o prazo mínimo entre reanálises, a ordem da tabela, a leitura do PDF e o retrato que a reanálise grava ficam no
// servidor (bi/credito.py, bi/reanalise.py e bi/serasa.py); aqui é a apresentação.
//
// Cores: só verde (bom) e vermelho (ruim), num tom cada, pelo que o número é comparado (o que bate exato fica verde);
// o que não é comparado com nada fica neutro (cinza).
import { api, esc, fmt, icone, identidadeCliente, animarContadores, animarEntradas, ligarTooltips, guardar, ler, toast, MESES,
  clicarOrdem, lerNiveis, mesmosNiveis, marcaOrdem, linhaOrdem } from "./util.js";
import { anel } from "./graficos.js";
import { ligarTelaCheia, sairTelaCheia, reajustarTelaCheia } from "./telacheia.js";

const COR = { bom: "var(--cr-bom)", ruim: "var(--cr-ruim)", neutro: "var(--cr-neutro)" };
const TOLERANCIA = 7; // dias depois do vencimento em que o título ainda é pontual (bi/credito.py)
// A situação contra a tolerância: até 7 dias de atraso é verde (a vencer, vencido há pouco, quitado em dia).
const SITUACAO = {
  a_vencer: { rotulo: "A vencer", classe: "bom", icone: "calendario" },
  vencido: { rotulo: "Vencido", classe: "bom", icone: "calendario" },
  inadimplente: { rotulo: "Inadimplente", classe: "ruim", icone: "alerta" },
  quitado: { rotulo: "Quitado", classe: "bom", icone: "certo" },
  quitado_atraso: { rotulo: "Quitado com atraso", classe: "ruim", icone: "alerta" },
};
// Colunas da tabela (chave = a coluna de ordenar no servidor) e o sentido do primeiro clique. A tabela tem uma linha
// por parcela, agrupadas por boleto; sem as parcelas uma a uma no cache, uma por título (a coluna Nota vira Título).
const COLUNAS = [
  { chave: "emissao", rotulo: "Emissão", sentido: "desc" },
  { chave: "titulo", rotulo: "Nota", sentido: "desc", esq: true },
  { chave: "cliente", rotulo: "Cliente", sentido: "asc", esq: true, soVarios: true },
  { chave: "vendedor", rotulo: "Vendedor", sentido: "asc", esq: true },
  { chave: "vencimento", rotulo: "Vencimento", sentido: "desc" },
  { chave: "quitacao", rotulo: "Quitação", sentido: "desc" },
  { chave: "valor", rotulo: "Valor", sentido: "desc" },
  { chave: "pago", rotulo: "Valor já pago", sentido: "desc" },
  { chave: "dias", rotulo: "Atraso", dica: "dias de atraso", sentido: "desc" },
  { chave: "situacao", rotulo: "Situação", sentido: "desc", esq: true },
];
// A ordem em níveis (util.js): [{ campo, desc }], o primeiro manda e os outros desempatam. Vai ao servidor como
// ordem=valor,cliente&sentido=desc,asc e fica no link e no navegador como o=valor-desc.cliente-asc.
const ORDEM_PADRAO = [{ campo: "emissao", desc: true }];
const colunaDe = (chave) => COLUNAS.find((c) => c.chave === chave);
// O nome da coluna na tela: sem as parcelas uma a uma (por título), a coluna da nota mostra o código do título.
const rotuloDe = (c, d) => (c.chave === "titulo" && d?.por_parcela === false ? "Título" : c.rotulo);
const textoDaOrdem = (niveis) => niveis.map((n) => `${n.campo}-${n.desc ? "desc" : "asc"}`).join(".");
const maiuscula = (t) => t.charAt(0).toUpperCase() + t.slice(1);
// O nome do prazo sem espaços a mais, para comparar (o servidor compara assim: bi/ordem_gravacao.py, nome_prazo).
const nomePrazo = (t) => (t || "").split(/\s+/).join(" ").trim();

let ctx = null;
// limite: o limite total pedido no parecer (some ao trocar de cliente); analise: o pedido do parecer em andamento.
// parecer: o último parecer mostrado (o registro grava o pedido dele); reanalises: o que /api/credito/reanalises
// trouxe do cliente (historico: o pedido em andamento); rascunho: o que foi digitado no registro, que fica quando a
// página é refeita por um filtro e some ao trocar de cliente ou depois de registrar; serasa: o que /api/credito/serasa
// trouxe do cliente (lendoSerasa: o pedido em andamento; enviandoSerasa: um PDF subindo); rentab: o que
// /api/credito/rentabilidade trouxe dos clientes escolhidos (lendoRentab: o pedido em andamento); chaveTemporaria: a
// chave do envio da liberação temporária em andamento.
const estado = { clientes: [], mes: null, ano: null, vendedor: null, ordens: ORDEM_PADRAO, limite: null, dados: null, pedido: 0,
  busca: 0, analise: 0, parecer: null, reanalises: null, historico: 0, rascunho: null, serasa: null, lendoSerasa: 0,
  enviandoSerasa: false, rentab: null, lendoRentab: 0, vigia: 0, chaveTemporaria: null };

export function montarCredito(container, contexto) {
  ctx = contexto;
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const num = (t) => (t && Number.isInteger(Number(t)) && Number(t) > 0 ? Number(t) : null);
  const valor = (t) => (t && Number.isFinite(Number(t)) && Number(t) > 0 ? Number(t) : null);
  // "valor-desc.cliente-asc" (o link antigo, "valor-desc", é uma coluna só); o que não vale fica de fora
  const ordem = (t) => lerNiveis(String(t || "").split(".").map((p) => {
    const [campo, sentido] = p.split("-");
    return ["asc", "desc"].includes(sentido) ? { campo, desc: sentido === "desc" } : null;
  }), colunaDe, ORDEM_PADRAO);
  if (["c", "m", "a", "v", "o", "l"].some((k) => q.has(k))) {
    Object.assign(estado, {
      clientes: (q.get("c") || "").split(",").map(num).filter(Boolean).map((id) => ({ id, nome: "" })),
      mes: num(q.get("m")), ano: num(q.get("a")), vendedor: num(q.get("v")), ordens: ordem(q.get("o")),
      limite: valor(q.get("l")),
    });
  } else if (!estado.dados) {
    const s = ler("mv-credito", {});
    Object.assign(estado, { clientes: Array.isArray(s.c) ? s.c.filter((c) => num(c?.id)) : [], mes: num(s.m),
      ano: num(s.a), vendedor: num(s.v), ordens: ordem(s.o), limite: valor(s.l) });
  }
  estado.dados = null;

  container.innerHTML = `
    <div class="controles entra" style="--i:0">
      <div class="proj-titulo"><span class="proj-icone">${icone("cartao")}</span>
        <div><b>Reavaliação de crédito</b><small>títulos a receber de venda, sem os cancelados</small></div></div>
      <div class="filtros">
        <div class="cr-busca" id="cr-busca">
          <label class="campo sem-seta"><span class="ic-campo">${icone("busca")}</span>
            <input type="search" id="cr-cliente" placeholder="Cliente: nome, razão social ou CNPJ" autocomplete="off" spellcheck="false"
              role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="cr-sugestoes" aria-label="Adicionar cliente"></label>
          <div class="multi-painel cr-sugestoes" id="cr-sugestoes" role="listbox" aria-multiselectable="true" aria-label="Clientes encontrados" hidden></div>
        </div>
        <label class="campo"><span class="ic-campo">${icone("calendario")}</span><select id="cr-mes" aria-label="Mês de emissão">
          <option value="">Todos os meses</option>${MESES.map((m, i) => `<option value="${i + 1}">${maiuscula(m)}</option>`).join("")}</select></label>
        <label class="campo"><span class="ic-campo">${icone("calendario")}</span><select id="cr-ano" aria-label="Ano de emissão">
          <option value="">Todos os anos</option></select></label>
        <label class="campo"><span class="ic-campo">${icone("usuario")}</span><select id="cr-vendedor" aria-label="Vendedor do título">
          <option value="">Todos os vendedores</option></select></label>
        <button class="btn btn-limpar" type="button" id="cr-limpar" hidden>${icone("x")}Limpar filtros</button>
        <a class="btn cr-novo" href="#/credito-capa" title="A capa de análise de crédito de um cadastro novo ou de uma reanálise">${icone("caderneta")}<span>Capa de análise de crédito</span></a>
        <a class="btn cr-novo" href="#/credito-avalista" title="O contrato de avalista: para quando o cliente compra num CNPJ que não está no nome dele">${icone("escudo")}<span>Avalista</span></a>
        ${ctx.admin ? `<a class="btn btn-config" href="#/config-credito" title="Prazo mínimo entre reanálises, validade dos dados do Serasa e quem pode gravar no ERP">${icone("ajustes")}<span>Configurar</span></a>` : ""}
      </div>
      <div class="cr-escolhidos" id="cr-escolhidos" aria-label="Clientes escolhidos" hidden></div>
    </div>
    <div id="cr-avisos"></div>
    <div id="cr-conteudo"><div class="grade secao">
      <div class="kpis n4"><div class="esqueleto" style="height:150px"></div><div class="esqueleto" style="height:150px"></div><div class="esqueleto" style="height:150px"></div><div class="esqueleto" style="height:150px"></div></div>
      <div class="kpis n4"><div class="esqueleto" style="height:190px"></div><div class="esqueleto" style="height:190px"></div><div class="esqueleto" style="height:190px"></div><div class="esqueleto" style="height:190px"></div></div>
      <div class="esqueleto" style="height:360px"></div></div>
    </div>`;

  ligarBusca(container);
  desenharEscolhidos();
  const sel = (id, chave) => container.querySelector(id).addEventListener("change", (e) => {
    estado[chave] = e.target.value ? Number(e.target.value) : null;
    carregar();
  });
  sel("#cr-mes", "mes");
  sel("#cr-ano", "ano");
  sel("#cr-vendedor", "vendedor");
  container.querySelector("#cr-limpar").addEventListener("click", () => {
    Object.assign(estado, { clientes: [], mes: null, ano: null, vendedor: null, limite: null, rascunho: null });
    container.querySelector("#cr-cliente").value = "";
    desenharEscolhidos();
    carregar();
  });
  container.querySelector("#cr-escolhidos").addEventListener("click", (e) => {
    const b = e.target.closest("[data-tirar]");
    if (b) tirarCliente(Number(b.dataset.tirar));
  });
  carregar();
}

// Ordenar a tabela: o servidor ordena o filtro inteiro (sem cliente, a tabela mostra só uma parte dos títulos).
// O clique fica no próprio cartão, que em tela cheia sai de #cr-conteudo. A coluna clicada vai para a frente e as
// clicadas antes continuam desempatando (util.js: clicarOrdem).
function ligarOrdem(card) {
  card?.addEventListener("click", (e) => {
    if (e.target.closest("[data-ordem-padrao]")) {
      estado.ordens = ORDEM_PADRAO;
      carregar(false, true);
      return;
    }
    const b = e.target.closest("[data-ordem]");
    if (!b) return;
    const col = colunaDe(b.dataset.ordem);
    if (!col) return;
    estado.ordens = clicarOrdem(estado.ordens, col.chave, col.sentido === "desc", (id) => colunaVisivel(id, estado.dados));
    carregar(false, true);
  });
}

// O Cliente só aparece com nenhum ou vários clientes escolhidos.
const colunaVisivel = (chave, d) => { const c = colunaDe(chave); return !!c && (!c.soVarios || !d || d.clientes.length !== 1); };

export function recarregarCredito() { if (ctx) carregar(true); }

function atualizarUrl() {
  const o = mesmosNiveis(estado.ordens, ORDEM_PADRAO) ? null : textoDaOrdem(estado.ordens);
  guardar("mv-credito", { c: estado.clientes, m: estado.mes, a: estado.ano, v: estado.vendedor, o, l: estado.limite });
  if (!location.hash.startsWith("#/credito")) return; // trocou de página enquanto carregava
  const p = new URLSearchParams();
  if (estado.clientes.length) p.set("c", estado.clientes.map((c) => c.id).join(","));
  if (estado.mes) p.set("m", estado.mes);
  if (estado.ano) p.set("a", estado.ano);
  if (estado.vendedor) p.set("v", estado.vendedor);
  if (o) p.set("o", o);
  if (estado.limite && estado.clientes.length === 1) p.set("l", estado.limite);
  history.replaceState(null, "", `#/credito${p.toString() ? "?" + p : ""}`);
  const limpar = document.getElementById("cr-limpar");
  if (limpar) limpar.hidden = !estado.clientes.length && !estado.mes && !estado.ano && !estado.vendedor;
}

// soTabela: só a ordem mudou; troca a tabela sem refazer (e reanimar) o resto da página, e sem sair da tela cheia.
async function carregar(silencioso = false, soTabela = false) {
  const conteudo = document.getElementById("cr-conteudo");
  if (!conteudo) return;
  const pedido = ++estado.pedido;
  const alvo = (soTabela && document.getElementById("cr-tabela")) || conteudo;
  if (alvo === conteudo) sairTelaCheia();
  if (estado.dados) alvo.classList.add("recarregando");
  atualizarUrl();
  try {
    const p = new URLSearchParams();
    if (estado.clientes.length) p.set("clientes", estado.clientes.map((c) => c.id).join(","));
    if (estado.mes) p.set("mes", estado.mes);
    if (estado.ano) p.set("ano", estado.ano);
    if (estado.vendedor) p.set("vendedor", estado.vendedor);
    if (!mesmosNiveis(estado.ordens, ORDEM_PADRAO)) {
      p.set("ordem", estado.ordens.map((n) => n.campo).join(","));
      p.set("sentido", estado.ordens.map((n) => (n.desc ? "desc" : "asc")).join(","));
    }
    const d = await api(`/api/credito?${p}`);
    if (pedido !== estado.pedido) return;
    estado.dados = d;
    // só completa os nomes (do link ou do navegador): a lista pode ter mudado enquanto a resposta vinha
    const nomes = new Map(d.clientes.map((c) => [c.id, c.nome]));
    estado.clientes = estado.clientes.map((c) => ({ ...c, nome: nomes.get(c.id) || c.nome }));
    atualizarUrl();
    desenharEscolhidos();
    preencherFiltros(d);
    ctx.subtitulo(d);
    document.getElementById("cr-avisos").innerHTML = (d.avisos || [])
      .map((a) => `<div class="aviso">${icone("alerta")}<span>${esc(a)}</span></div>`).join("");
    if (alvo !== conteudo) {
      // o cartão fica (com o botão e, se for o caso, em tela cheia); só o que tem dentro dele é trocado
      const novo = document.createElement("template");
      novo.innerHTML = tabela(d, 0, false);
      const botao = alvo.querySelector(":scope > .btn-tela-cheia");
      alvo.replaceChildren(...novo.content.querySelector("#cr-tabela").childNodes, ...(botao ? [botao] : []));
      posRender(alvo);
      reajustarTelaCheia();
      return;
    }
    conteudo.innerHTML = render(d);
    posRender(conteudo);
    ligarOrdem(document.getElementById("cr-tabela"));
    ligarSerasa();
    ligarAnalise();
    ligarReanalises();
    ligarRentabilidade();
  } catch (e) {
    if (pedido !== estado.pedido) return;
    if (e.status === 400 && (estado.clientes.length || estado.ano || estado.vendedor || !mesmosNiveis(estado.ordens, ORDEM_PADRAO))) {
      // filtro guardado neste navegador que não vale mais (cliente apagado, ano fora dos dados): volta a todos
      Object.assign(estado, { clientes: [], ano: null, vendedor: null, ordens: ORDEM_PADRAO, limite: null, rascunho: null });
      desenharEscolhidos();
      toast(e.message, "erro");
      return carregar(silencioso);
    }
    const ic = e.status === 403 ? "cadeado" : "alerta";
    const msg = e.status === 403 || e.status === 503 ? esc(e.message) : `Não foi possível carregar: ${esc(e.message)}`;
    sairTelaCheia(); // a tabela em tela cheia (ao ordenar) também some
    conteudo.innerHTML = `<div class="cartao secao vazio">${icone(ic)}<p>${msg}</p></div>`;
    if (!silencioso && e.status !== 403 && e.status !== 503) toast(e.message, "erro");
  } finally {
    if (pedido === estado.pedido) alvo.classList?.remove("recarregando");
  }
}

function preencherFiltros(d) {
  const opcoes = (el, lista, todos, valor) => {
    el.innerHTML = `<option value="">${todos}</option>` + lista.map((o) => `<option value="${o.id}">${esc(o.nome)}</option>`).join("");
    el.value = valor ? String(valor) : "";
  };
  opcoes(document.getElementById("cr-ano"), d.opcoes.anos.map((a) => ({ id: a, nome: a })), "Todos os anos", d.filtros.ano);
  opcoes(document.getElementById("cr-vendedor"), d.opcoes.vendedores, "Todos os vendedores", d.filtros.vendedor);
  document.getElementById("cr-mes").value = d.filtros.mes ? String(d.filtros.mes) : "";
}

// ---------- clientes escolhidos ----------
function desenharEscolhidos() {
  const el = document.getElementById("cr-escolhidos");
  if (!el) return;
  el.hidden = !estado.clientes.length;
  el.innerHTML = estado.clientes.map((c) => `
    <span class="cr-chip"><span>${esc(c.nome || `Cliente ${c.id}`)}</span>
      <button type="button" data-tirar="${c.id}" aria-label="Tirar ${esc(c.nome || `o cliente ${c.id}`)}" title="Tirar da seleção">${icone("x")}</button></span>`).join("")
    + (estado.clientes.length > 1 ? `<span class="cr-chip-soma">${estado.clientes.length} clientes · os limites somam</span>` : "");
  const campo = document.getElementById("cr-cliente");
  campo.placeholder = estado.clientes.length ? "Adicionar outro cliente" : "Cliente: nome, razão social ou CNPJ";
}

let esperaCarregar = null;
function mudouClientes() {
  estado.limite = null; // o limite pedido e o registro começado eram de outro cliente
  estado.rascunho = null;
  desenharEscolhidos();
  clearTimeout(esperaCarregar); // marcando vários seguidos na lista, carrega uma vez só
  esperaCarregar = setTimeout(() => carregar(), 350);
}

function tirarCliente(id) {
  estado.clientes = estado.clientes.filter((c) => c.id !== id);
  mudouClientes();
}

// ---------- busca de cliente (no servidor: são milhares) ----------
function ligarBusca(container) {
  const campo = container.querySelector("#cr-cliente");
  const lista = container.querySelector("#cr-sugestoes");
  let achados = [], ativo = -1, espera = null;
  const escolhido = (id) => estado.clientes.some((c) => c.id === id);

  const fechar = () => { lista.hidden = true; campo.setAttribute("aria-expanded", "false"); ativo = -1; };
  const desenhar = (texto) => {
    if (!achados.length) {
      lista.innerHTML = `<p class="multi-vazio">${texto ? "Nenhum cliente com esse nome, razão social ou CNPJ." : "Digite o nome, a razão social ou o CNPJ do cliente."}</p>`;
    } else {
      lista.innerHTML = achados.map((c, i) => `
        <button type="button" class="multi-op cr-op${i === ativo ? " ativo" : ""}" role="option" aria-selected="${escolhido(c.id)}" data-i="${i}">
          <span class="cr-marca${escolhido(c.id) ? " sim" : ""}">${icone("visto")}</span>
          <span class="n">${esc(c.nome)}${c.bloqueado ? ` <span class="cr-tag-bloqueio">${icone("cadeado")}bloqueado no ERP</span>` : ""}<small>${[...identidadeCliente(c), ...(c.carteira ? [`carteira ${esc(c.carteira)}`] : []), c.titulos ? `${fmt.num(c.titulos)} títulos` : "sem títulos"].join(" · ")}</small></span>
        </button>`).join("");
    }
    lista.hidden = false;
    campo.setAttribute("aria-expanded", "true");
  };
  // Marca ou desmarca e deixa a lista aberta, para escolher outro da mesma busca (ex.: as lojas de uma rede).
  const alternar = (c) => {
    if (escolhido(c.id)) tirarCliente(c.id);
    else {
      estado.clientes = [...estado.clientes, { id: c.id, nome: c.nome }];
      mudouClientes();
    }
    desenhar(campo.value.trim());
  };
  const buscar = async () => {
    const texto = campo.value.trim();
    const pedido = ++estado.busca;
    if (!texto) { achados = []; desenhar(""); return; }
    try {
      const r = await api(`/api/credito/busca?texto=${encodeURIComponent(texto)}`);
      if (pedido !== estado.busca) return;
      achados = r.clientes;
      ativo = achados.length ? 0 : -1;
      desenhar(texto);
    } catch (e) {
      if (pedido === estado.busca) { fechar(); toast(e.message, "erro"); }
    }
  };

  campo.addEventListener("input", () => {
    clearTimeout(espera);
    espera = setTimeout(buscar, 220);
  });
  campo.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!achados.length) return;
      e.preventDefault();
      ativo = (ativo + (e.key === "ArrowDown" ? 1 : -1) + achados.length) % achados.length;
      desenhar(campo.value.trim());
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (!lista.hidden && achados[ativo]) alternar(achados[ativo]);
    } else if (e.key === "Escape") {
      fechar();
      campo.value = "";
    } else if (e.key === "Backspace" && !campo.value && estado.clientes.length) {
      tirarCliente(estado.clientes[estado.clientes.length - 1].id); // apagar com o campo vazio tira o último
    }
  });
  lista.addEventListener("mousedown", (e) => e.preventDefault()); // não tira o foco do campo antes do clique
  lista.addEventListener("click", (e) => {
    const b = e.target.closest("[data-i]");
    if (b) { ativo = Number(b.dataset.i); alternar(achados[ativo]); }
  });
  campo.addEventListener("blur", () => { fechar(); campo.value = ""; achados = []; });
}

// ---------- apoio ----------
function descricaoPeriodo(f) {
  if (!f.mes && !f.ano) return "todo o histórico";
  if (f.mes && f.ano) return `${MESES[f.mes - 1]} de ${f.ano}`;
  return f.mes ? `${MESES[f.mes - 1]} de todos os anos` : `${f.ano}`;
}

function descricaoFiltro(d) {
  const v = d.filtros.vendedor && d.opcoes.vendedores.find((o) => o.id === d.filtros.vendedor);
  return `emissão em ${descricaoPeriodo(d.filtros)}${v ? ` · vendido por ${v.nome}` : ""}`;
}

function nomeClientes(d) {
  if (!d.clientes.length) return "Todos os clientes";
  return d.clientes.length === 1 ? d.clientes[0].nome : `${d.clientes.length} clientes`;
}

export function textoSubtitulo(d) {
  return `${nomeClientes(d)} · ${maiuscula(descricaoPeriodo(d.filtros))}`;
}

const cab = (titulo, ic) =>
  `<div class="kpi-cab"><span class="kpi-rotulo"><span class="kpi-icone">${icone(ic)}</span>${esc(titulo)}</span>`;

// Quantos caracteres o valor terá no fim da contagem: o CSS encolhe os longos (milhões) para caberem no cartão.
const largura = (valor, formato) => ` style="--n:${fmt[formato](valor).length}"`;

function kpiValor(i, cor, titulo, ic, valor, formato, meta, rodape = []) {
  return `
  <article class="cartao kpi kpi-simples entra" style="--i:${i};--cor:${cor}">
    ${cab(titulo, ic)}</div>
    <div class="kpi-corpo"><div>
      ${valor == null ? `<div class="kpi-valor kpi-na">—</div>`
        : `<div class="kpi-valor" data-contar="${valor}" data-fmt="${formato}"${largura(valor, formato)}>0</div>`}
      <div class="kpi-meta">${meta}</div>
    </div></div>
    ${rodape.length ? `<div class="kpi-rodape">${rodape.map(([a, b]) => `<div class="linha-r"><span>${a}</span><b>${b}</b></div>`).join("")}</div>` : ""}
  </article>`;
}

function kpiSemCliente(i, cor, titulo, ic, meta = "O limite e o prazo são do cadastro de cada cliente.") {
  return `
  <article class="cartao kpi kpi-simples entra" style="--i:${i};--cor:${cor}">
    ${cab(titulo, ic)}</div>
    <div class="kpi-corpo"><div><div class="kpi-valor kpi-na">Escolha um cliente</div>
      <div class="kpi-meta">${meta}</div></div></div>
  </article>`;
}

// Prazo ou vendedor da carteira de vários clientes: o mesmo para todos, ou quantos diferentes.
const umOuVarios = (lista, varios) => (lista.length === 1 ? esc(lista[0]) : `${lista.length} ${varios}`);

// ---------- estrutura ----------
function render(d) {
  const k = d.cartoes, cr = d.credito, n = d.clientes.length;
  const periodo = descricaoFiltro(d);
  let h = n ? cabecalhoClientes(d) : "";
  if (n === 1) h += cartaoSerasa(2) + cartaoAnalise(d, 3) + cartaoReanalises(4);
  // Compras, quantidade, ticket e limite não são comparados com nada: neutros.
  h += `<section class="kpis secao n4">
    ${kpiValor(1, COR.neutro, "Valor total das compras", "moeda", k.valor, "moeda", periodo)}
    ${kpiValor(2, COR.neutro, "Quantidade de compras", "recibo", k.quantidade, "num", "títulos a receber de venda")}
    ${kpiValor(3, COR.neutro, "Ticket médio", "etiqueta", k.ticket, "moeda", "valor ÷ quantidade de compras")}
    ${kpiInadimplencia(4, k, periodo)}
  </section>`;
  h += `<section class="kpis secao n4">
    ${kpiPontualidade(5, k, d.regra_parecer)}
    ${cr ? kpiValor(6, COR.neutro, "Limite de crédito", "cartao", cr.limite, "moeda",
      n > 1 ? `soma dos limites de ${n} clientes` : cr.limite > 0 ? "do cadastro do cliente" : "sem limite no cadastro",
      [["Prazo", umOuVarios(cr.prazos, "prazos diferentes")],
       ["Vendedor da carteira", umOuVarios(cr.carteiras, "vendedores")]])
      : kpiSemCliente(6, COR.neutro, "Limite de crédito", "cartao")}
    ${cr ? kpiUtilizado(7, cr) : kpiSemCliente(7, COR.neutro, "Limite já utilizado", "tendencia",
      "Tudo o que o cliente ainda tem em aberto.")}
    ${cr ? kpiRestante(8, cr) : kpiSemCliente(8, COR.neutro, "Limite restante", "escudo")}
  </section>`;
  if (n) h += cartaoRentabilidade(9);
  h += tabela(d, 10);
  h += comoCalcula(d, 11);
  return h;
}

function posRender(raiz) {
  ligarTelaCheia(raiz);
  animarContadores(raiz);
  animarEntradas(raiz);
  ligarTooltips(raiz);
}

// O que está em aberto contra o limite: passou dele (o restante ficou negativo) é vermelho; igual ao limite, ainda verde.
const passouDoLimite = (cr) => cr.restante < -0.005;

function chipsSituacao(d) {
  const cr = d.credito, k = d.cartoes, chips = [];
  if (k.inadimplencia > 0) chips.push(`<span class="status ruim">${icone("alerta")}Inadimplente</span>`);
  if (cr.limite > 0 && passouDoLimite(cr)) chips.push(`<span class="status ruim">${icone("alerta")}Passou do limite</span>`);
  if (!chips.length && cr.em_aberto === 0) chips.push(`<span class="status bom">${icone("certo")}Nada em aberto</span>`);
  if (cr.bloqueados) { // o bloqueio no cadastro do ERP vem primeiro
    const n = cr.bloqueados, varios = d.clientes.length > 1;
    chips.unshift(`<span class="status ruim">${icone("cadeado")}${varios ? `${n} bloqueado${n === 1 ? "" : "s"} no ERP` : "Bloqueado no ERP"}</span>`);
  }
  return chips.join("");
}

// O bloqueio de hoje no cadastro do ERP (bi/credito.py _bloqueios): bloqueado, com a data e a observação; desbloqueado,
// a observação que ficou no campo (a de um bloqueio antigo, quase sempre). Sem o dado ainda, o aviso do topo explica.
function notaBloqueio(b) {
  if (!b || (!b.bloqueado && !b.observacao)) return "";
  const obs = b.observacao ? `<span class="cr-obs">${esc(b.observacao)}</span>` : "";
  if (b.bloqueado) {
    return `<p class="cr-erp ruim cr-erp-bloqueio">${icone("cadeado")}<span><b>Bloqueado no ERP${b.data ? ` desde ${fmt.data(b.data)}` : ""}.</b>
      ${obs ? `Observação no cadastro: ${obs}` : "Sem observação no cadastro."}</span></p>`;
  }
  return `<p class="cr-erp cr-erp-bloqueio">${icone("info")}<span>Não está bloqueado no ERP. No campo do bloqueio ficou a
    observação${b.data ? ` de ${fmt.data(b.data)}` : ""}: ${obs}</span></p>`;
}

// Na tabela de vários clientes: o bloqueio com a observação no balão.
function celulaBloqueio(b) {
  if (!b) return "…";
  if (!b.bloqueado) return "—";
  const tt = b.observacao ? ` data-tt="${esc(`<div class='tt-t'>Observação no cadastro do ERP</div><span class='cr-obs'>${esc(b.observacao)}</span>`)}"` : "";
  return `<span class="status ruim"${tt}>${icone("cadeado")}${b.data ? `desde ${fmt.data(b.data)}` : "bloqueado"}</span>`;
}

function cabecalhoClientes(d) {
  if (d.clientes.length === 1) {
    const c = d.clientes[0];
    const nota = notaBloqueio(c.bloqueio);
    return `
    <section class="cartao secao entra cr-cliente${nota ? " com-bloqueio" : ""}" style="--i:1">
      <span class="cr-cliente-icone">${icone("loja")}</span>
      <div class="cr-cliente-nome"><b>${esc(c.nome)}</b>
        <small>código ${c.id}${c.carteira ? ` · carteira de ${esc(c.carteira)}` : ""} · prazo ${esc(c.prazo || "não informado")}</small></div>
      <div class="cr-cliente-chips">${chipsSituacao(d)}</div>
      ${nota}
    </section>`;
  }
  const cr = d.credito;
  const comBloqueio = cr.bloqueados != null; // sem o dado ainda (o aviso do topo explica), a coluna não aparece
  return `
  <section class="cartao secao entra" style="--i:1">
    <div class="cr-cliente cr-cliente-varios">
      <span class="cr-cliente-icone">${icone("loja")}</span>
      <div class="cr-cliente-nome"><b>${d.clientes.length} clientes</b><small>os limites e o que está em aberto somam</small></div>
      <div class="cr-cliente-chips">${chipsSituacao(d)}</div>
    </div>
    <p class="cr-analise-dica">${icone("escudo")}Para analisar um limite novo, deixe só um cliente escolhido.</p>
    <div class="tabela-rolagem"><table class="dados cr-varios">
      <thead><tr><th>Cliente</th><th>Prazo</th><th>Limite</th><th>Em aberto</th><th>Restante</th>${comBloqueio ? "<th>Bloqueio no ERP</th>" : ""}</tr></thead>
      <tbody>${d.clientes.map((c) => `<tr>
        <td class="cr-nome">${esc(c.nome)}<small>código ${c.id}${c.carteira ? ` · carteira de ${esc(c.carteira)}` : ""}</small></td>
        <td>${esc(c.prazo || "—")}</td><td>${fmt.moeda2(c.limite)}</td><td>${fmt.moeda2(c.em_aberto)}</td>
        <td class="${passouDoLimite(c) ? "cr-negativo" : ""}">${fmt.moeda2(c.restante)}</td>
        ${comBloqueio ? `<td class="centro">${celulaBloqueio(c.bloqueio)}</td>` : ""}</tr>`).join("")}</tbody>
      <tfoot><tr><td>Total</td><td></td><td>${fmt.moeda2(cr.limite)}</td><td>${fmt.moeda2(cr.em_aberto)}</td>
        <td class="${passouDoLimite(cr) ? "cr-negativo" : ""}">${fmt.moeda2(cr.restante)}</td>
        ${comBloqueio ? `<td class="centro">${cr.bloqueados ? `${cr.bloqueados} bloqueado${cr.bloqueados === 1 ? "" : "s"}` : "nenhum bloqueado"}</td>` : ""}</tr></tfoot>
    </table></div>
  </section>`;
}

// Pontualidade contra o "ok" da regra do parecer (90%): 90% exato é verde.
// A pontualidade e a inadimplência contam parcela a parcela (k.unidade "parcelas"); sem as parcelas uma a uma no
// cache, por título.
function kpiPontualidade(i, k, regra) {
  const ok = regra?.pontual_ok ?? 0.9;
  const cor = k.pontualidade == null ? COR.neutro : k.pontualidade + 1e-9 >= ok ? COR.bom : COR.ruim;
  const porTitulo = k.unidade === "titulos";
  return `
  <article class="cartao kpi entra" style="--i:${i};--cor:${cor}">
    ${cab("Pontualidade", "certo")}</div>
    <div class="kpi-corpo">
      ${anel({ pct: k.pontualidade ?? 0, cor, rotulo: "pontual", tamanho: 96 })}
      <div>
        ${k.pontualidade == null ? `<div class="kpi-valor kpi-na">—</div><div class="kpi-meta">${porTitulo ? "nenhum título quitado" : "nenhuma parcela quitada"} no filtro</div>`
          : `<div class="kpi-valor" data-contar="${k.pontualidade}" data-fmt="pct">0%</div>
             <div class="kpi-meta"><b>${fmt.num(k.quitados - k.quitados_atrasados)}</b> de ${fmt.num(k.quitados)} ${porTitulo ? "quitados" : `parcela${k.quitados === 1 ? " quitada" : "s quitadas"}`} até 7 dias depois do vencimento</div>`}
      </div>
    </div>
  </article>`;
}

function kpiInadimplencia(i, k, periodo) {
  const cor = k.inadimplencia > 0 ? COR.ruim : COR.bom;
  return kpiValor(i, cor, "Inadimplência", "alerta", k.inadimplencia, "moeda", k.unidade === "titulos"
    ? `falta pagar dos títulos vencidos há mais de ${TOLERANCIA} dias · ${periodo}`
    : `falta pagar das parcelas vencidas há mais de ${TOLERANCIA} dias · ${periodo}`);
}

// Restante contra zero: zero (usou o limite exato) ainda é verde.
function kpiRestante(i, cr) {
  const passou = passouDoLimite(cr);
  const cor = passou ? COR.ruim : COR.bom;
  const usado = cr.usado ?? (cr.em_aberto > 0 ? 1 : 0);
  const escala = Math.max(1, usado);
  const meta = cr.limite > 0
    ? (passou ? `<b>passou ${fmt.moeda(-cr.restante)}</b> do limite` : `${fmt.pct(cr.usado, 0)} do limite em uso`)
    : "sem limite no cadastro";
  return `
  <article class="cartao kpi kpi-simples entra" style="--i:${i};--cor:${cor}">
    ${cab("Limite restante", "escudo")}</div>
    <div class="kpi-corpo"><div>
      <div class="kpi-valor${passou ? " cr-negativo" : ""}" data-contar="${cr.restante}" data-fmt="moeda"${largura(cr.restante, "moeda")}>0</div>
      <div class="kpi-meta">${meta}</div>
      <div class="medidor">
        <div class="medidor-trilho"><span class="enche" data-largura="${(Math.min(usado, escala) / escala) * 100}%"></span>${escala > 1 ? `<span class="alvo" style="left:${(1 / escala) * 100}%"></span>` : ""}</div>
        <div class="medidor-escala"><span>utilizado ${fmt.moeda(cr.em_aberto)}</span><span>limite ${fmt.moeda(cr.limite)}</span></div>
      </div>
    </div></div>
  </article>`;
}

// Limite já utilizado: tudo o que o cliente ainda tem em aberto (os títulos em aberto menos as parcelas já pagas).
function kpiUtilizado(i, cr) {
  const titulos = `${fmt.num(cr.qtd_abertos)} título${cr.qtd_abertos === 1 ? "" : "s"} em aberto`;
  const meta = cr.limite > 0 ? `${titulos} · ${fmt.pct(cr.usado, 0)} do limite` : titulos;
  const rodape = cr.pago_parcelas > 0
    ? [["Títulos em aberto", fmt.moeda(cr.titulos_abertos)],
       ["Parcelas já pagas", `− ${fmt.moeda(cr.pago_parcelas)}`]]
    : [];
  // contra o limite: até o limite (igual também) é verde
  return kpiValor(i, passouDoLimite(cr) ? COR.ruim : COR.bom, "Limite já utilizado",
    "tendencia", cr.em_aberto, "moeda", meta, rodape);
}

// O valor já pago de uma linha: do boleto inteiro (com "1 de 3 parcelas") ou de uma parcela (parcelas = 1).
function celulaPago(l) {
  const parcelas = l.parcelas > 1 ? `${l.pagas} de ${l.parcelas} parcelas pagas` : "";
  if (l.quitado) {
    return `<span class="fraco">${fmt.moeda2(l.pago)}</span>${parcelas ? `<small>${parcelas}</small>` : ""}`;
  }
  if (!l.pago) return parcelas ? `<span class="fraco">R$ 0,00</span><small>${parcelas}</small>` : `<span class="fraco">—</span>`;
  const tt = `Falta pagar ${fmt.moeda2(l.saldo)} de ${fmt.moeda2(l.valor)}`;
  return `<span class="cr-pago" data-tt="${esc(tt)}">${fmt.moeda2(l.pago)}</span><small>${parcelas || "pago em parte"}</small>`;
}

// A tabela vem do servidor com um boleto por item (b) e as parcelas dele em b.itens, na ordem do número. O boleto de uma
// parcela só é uma linha; o de várias é uma linha do boleto (nota, prazo, valor total e já pago) e uma linha por parcela
// logo abaixo, ligadas pelo fio à esquerda. Sem as parcelas uma a uma no cache, cada título é uma linha (como antes).
function tabela(d, i, animar = true) {
  const t = d.titulos, varios = d.clientes.length !== 1;
  // a ordem que o servidor usou, só com as colunas que aparecem (o Cliente some com um cliente só)
  const todas = (d.ordens || (d.ordem ? [d.ordem] : [])).map((o) => ({ campo: o.coluna, desc: o.sentido === "desc" }));
  const niveis = todas.filter((n) => colunaVisivel(n.campo, d));
  const padrao = !todas.length || mesmosNiveis(todas, ORDEM_PADRAO);
  const colunas = COLUNAS.filter((c) => varios || !c.soVarios);
  const nomeOrdem = niveis.map((n) => { const c = colunaDe(n.campo); return c.dica || rotuloDe(c, d).toLowerCase(); }).join(", depois ");
  const porParcela = d.por_parcela !== false;
  const plural = (n, um, varios_) => `${fmt.num(n)} ${n === 1 ? um : varios_}`;
  const parcelas = porParcela && t.parcelas != null && t.parcelas !== t.total ? ` · ${plural(t.parcelas, "parcela", "parcelas")}` : "";
  const sub = t.total > t.mostrando
    ? `${padrao ? `Os ${fmt.num(t.mostrando)} mais recentes` : `Os ${fmt.num(t.mostrando)} primeiros por ${esc(nomeOrdem)}`} de ${plural(t.total, "título", "títulos")}${parcelas} · ${esc(descricaoFiltro(d))}`
    : `${plural(t.total, "título", "títulos")}${parcelas} · ${esc(descricaoFiltro(d))}`;
  const dias = (l) => {
    if (l.dias_atraso == null) return "—";
    const tt = l.dias_atraso < 0 ? `${-l.dias_atraso} dia${l.dias_atraso === -1 ? "" : "s"} antes do vencimento`
      : l.quitado ? "dias entre o vencimento e a quitação" : `dias desde o vencimento até ${fmt.data(d.hoje)}`;
    return `<span class="cr-dias${l.dias_atraso > TOLERANCIA ? " atraso" : ""}" data-tt="${esc(tt)}">${fmt.num(l.dias_atraso)}</span>`;
  };
  const situacao = (s) => {
    const x = SITUACAO[s] || SITUACAO.a_vencer;
    return `<span class="status ${x.classe}">${icone(x.icone)}${x.rotulo}</span>`;
  };
  const th = (c) => {
    const m = marcaOrdem(niveis, c.chave), rotulo = rotuloDe(c, d);
    return `<th class="${c.esq ? "esq" : ""}"${m.aria}><button type="button" class="cr-ordem${m.classe}" data-ordem="${c.chave}"
      title="Ordenar por ${esc(c.dica || rotulo.toLowerCase())}">${esc(rotulo)}<span class="cr-seta" aria-hidden="true">${m.seta}</span></button></th>`;
  };
  const TIPO = { emissao: "data", vencimento: "data", quitacao: "data", cliente: "texto", vendedor: "texto" };
  const linha = t.linhas.length ? linhaOrdem(niveis, ORDEM_PADRAO, (id) => {
    const c = colunaDe(id);
    if (!c) return null;
    if (id === "situacao") return { rotulo: c.rotulo, sentidos: ["da melhor para a pior", "da pior para a melhor"] };
    return { rotulo: rotuloDe(c, d), tipo: TIPO[id] || "numero" };
  }) : "";
  // n: a posição da linha na tabela, para só as 20 primeiras entrarem animadas
  let n = 0;
  const estilo = () => ` style="--i:${Math.min(n++, 20)}"`;
  const nota = (b) => (b.nota ? esc(b.nota) : `<span class="fraco">${b.id}</span>`);
  const cliente = (b) => (varios ? `<td class="cr-nome cr-quebra">${esc(b.cliente || `Cliente cód. ${b.id_cliente}`)}<small>código ${b.id_cliente}</small></td>` : "");
  const daParcela = (p, pago) => `
        <td>${p.vencimento ? fmt.data(p.vencimento) : "—"}</td><td>${p.quitacao ? fmt.data(p.quitacao) : "—"}</td>
        <td>${fmt.moeda2(p.valor)}</td><td class="cr-pago-cel">${celulaPago(pago)}</td><td>${dias(p)}</td><td>${situacao(p.situacao)}</td>`;
  const boleto = (b) => {
    if (b.itens.length === 1) { // uma parcela só (ou um título, no modo por título): uma linha, como antes
      const p = b.itens[0];
      return `<tr${estilo()}>
        <td>${fmt.data(b.emissao)}</td><td class="cr-nota">${nota(b)}</td>${cliente(b)}<td class="cr-nome">${esc(b.vendedor)}</td>
        ${daParcela(p, { ...p, parcelas: b.parcelas, pagas: b.pagas })}</tr>`;
    }
    const k = b.itens.length;
    const topo = `<tr class="cr-boleto"${estilo()}>
        <td>${fmt.data(b.emissao)}</td>
        <td class="cr-nota"><b>${nota(b)}</b><small>boleto em ${k} parcelas${b.prazo ? ` · ${esc(b.prazo.toLowerCase())}` : ""}</small></td>
        ${cliente(b)}<td class="cr-nome">${esc(b.vendedor)}</td>
        <td></td><td></td>
        <td class="cr-total"><b>${fmt.moeda2(b.valor)}</b><small>total do boleto</small></td>
        <td class="cr-pago-cel">${celulaPago(b)}</td><td></td><td></td></tr>`;
    return topo + b.itens.map((p, j) => `<tr class="cr-parcela${j === k - 1 ? " fim" : ""}"${estilo()}>
        <td></td><td class="cr-nota">Parcela ${fmt.num(p.numero ?? j + 1)} de ${k}</td>${varios ? "<td></td>" : ""}<td></td>
        ${daParcela(p, { ...p, parcelas: 1, pagas: p.quitado ? 1 : 0 })}</tr>`).join("");
  };
  const corpo = t.linhas.length ? `
    <div class="tabela-rolagem"><table class="dados cr-titulos">
      <thead><tr>${colunas.map(th).join("")}</tr></thead>
      <tbody>${t.linhas.map(boleto).join("")}</tbody>
    </table></div>`
    : `<div class="vazio">${icone("recibo")}<p>Nenhum título neste filtro.</p></div>`;
  return `
  <section class="cartao secao${animar ? " entra" : ""}" id="cr-tabela" style="--i:${i}">
    <div class="cartao-cab">
      <div><h3>${icone("recibo")}Títulos${porParcela ? " e parcelas" : ""}</h3><p class="sub">${sub}</p></div>
    </div>
    ${linha}
    ${corpo}
  </section>`;
}

// ---------- rentabilidade: o lucro bruto com as contas da página CRM (bi/crm.py, Crm.rentabilidade) ----------
// Só dos clientes escolhidos: não muda com os filtros de mês, ano e vendedor. Não entra no parecer do limite novo.
const SUB_RENTAB = "o lucro bruto das vendas faturadas, com as mesmas contas da página CRM";
const mesCurto = (m) => `${MESES[Number(m.slice(5)) - 1].slice(0, 3)}/${m.slice(2, 4)}`;
const chaveClientes = () => estado.clientes.map((c) => c.id).join(",");
const cabRentab = (sub) => `<div class="cartao-cab"><div><h3>${icone("grafico")}Rentabilidade</h3><p class="sub">${sub}</p></div></div>`;
// O lucro e a margem contra zero: negativo (vendeu abaixo do custo) fica vermelho; o resto não é comparado com nada.
const corLucro = (v) => (v != null && v < -0.005 ? ' class="cr-v-ruim"' : "");
const textoMargem = (v) => (v == null ? "—" : `${fmt.num(v, 1)}%`);

function cartaoRentabilidade(i) {
  return `
  <section class="cartao secao entra cr-rentab" id="cr-rentab" style="--i:${i}">
    ${cabRentab(SUB_RENTAB)}
    <div class="esqueleto" style="height:110px"></div>
  </section>`;
}

function ligarRentabilidade() {
  desenharRentabilidade(); // a página refeita por um filtro já mostra a dos mesmos clientes enquanto lê de novo
  carregarRentabilidade();
}

async function carregarRentabilidade() {
  if (!document.getElementById("cr-rentab") || !estado.clientes.length) return;
  const chave = chaveClientes(), pedido = ++estado.lendoRentab;
  try {
    const r = await api(`/api/credito/rentabilidade?clientes=${chave}`);
    if (pedido !== estado.lendoRentab) return;
    estado.rentab = { ...r, chave };
  } catch (e) {
    if (pedido !== estado.lendoRentab) return;
    estado.rentab = { erro: e.message, chave };
  }
  desenharRentabilidade();
}

// A faixa no CRM: os clientes do CRM em 5 faixas iguais pelo lucro bruto; a 1ª é a dos 20% de maior lucro.
function faixaCrm(x, max) {
  const q = x.crm.quintil;
  const quem = q === 1 ? "os 20% de maior lucro do CRM" : q === 5 ? "os 20% de menor lucro do CRM (ou sem lucro)"
    : "faixas de 20% dos clientes do CRM, da 1ª (maior lucro) à 5ª";
  return numero("Faixa no CRM", `${q}ª de 5`, `${quem} · ${fmt.num(x.crm.pontos)} de ${fmt.num(max)} pontos na nota`);
}

function desenharRentabilidade() {
  const card = document.getElementById("cr-rentab"), r = estado.rentab;
  if (!card || !r || r.chave !== chaveClientes()) return;
  if (r.erro || r.indisponivel) {
    card.innerHTML = cabRentab(SUB_RENTAB) + `<div class="aviso">${icone(r.erro ? "alerta" : "info")}<span>${r.erro
      ? `Não foi possível calcular a rentabilidade: ${esc(r.erro)}` : esc(r.indisponivel)}</span></div>`;
    return;
  }
  const t = r.total, varios = r.clientes.length > 1, max = r.pontos[0], periodo = `${mesCurto(r.desde)} a ${mesCurto(r.ate)}`;
  const nomes = new Map((estado.dados?.clientes || []).map((c) => [c.id, c.nome]));
  const sub = `${SUB_RENTAB}, de ${periodo} (os meses com custo industrial), de qualquer vendedor · não muda com os
    filtros de mês, ano e vendedor`;
  const avisos = (r.avisos || []).map((a) => `<div class="aviso">${icone("alerta")}<span>${esc(a)}</span></div>`).join("");
  if (!t.faturamento) {
    card.innerHTML = cabRentab(sub) + avisos + `<p class="cr-hist-vazio">${varios ? "Nenhum dos clientes escolhidos teve"
      : "O cliente não teve"} venda faturada de ${periodo}.</p>`;
    return;
  }
  const um = r.clientes[0], comCrm = r.clientes.some((x) => x.crm || x.fora); // sem os dois: o CRM não fechou (aviso)
  const posicao = varios
    ? numero("No CRM", comCrm ? `${fmt.num(r.clientes.filter((x) => x.crm).length)} de ${fmt.num(r.clientes.length)} clientes` : "—",
      comCrm ? "a faixa de cada um está na tabela" : "")
    : um.crm ? faixaCrm(um, max) : numero("Faixa no CRM", "—", um.fora ? `fora do CRM: ${esc(um.fora)}` : "");
  const numeros = `
    <div class="cr-parecer-numeros cr-rentab-numeros">
      <div><span>Lucro bruto</span><b${corLucro(t.lucro)}>${fmt.moeda(t.lucro)}</b>${t.margem == null ? ""
        : `<small>margem bruta de ${textoMargem(t.margem)}</small>`}</div>
      ${numero("Faturamento", fmt.moeda(t.faturamento), t.sem_custo > 0
        ? `${fmt.moeda(t.sem_custo)} em produtos sem custo industrial ficaram fora do lucro e da margem`
        : "todos os produtos com custo industrial")}
      ${posicao}
    </div>`;
  const faixa = (x) => (x.crm ? `${x.crm.quintil}ª de 5<small>${fmt.num(x.crm.pontos)} de ${fmt.num(max)} pontos</small>`
    : x.fora ? `<span class="fraco" data-tt="${esc(`<div class='tt-t'>Fora do CRM</div>${esc(x.fora)}`)}">fora do CRM</span>` : "—");
  const porCliente = varios ? `
    <div class="tabela-rolagem cr-rentab-clientes"><table class="dados cr-serasa-tab">
      <thead><tr><th class="esq">Cliente</th><th>Faturamento</th><th>Lucro bruto</th><th>Margem</th><th class="esq">Faixa no CRM</th></tr></thead>
      <tbody>${r.clientes.map((x) => `<tr><td class="esq cr-quebra">${esc(nomes.get(x.id) || `Cliente ${x.id}`)}</td>
        <td>${fmt.moeda(x.faturamento)}</td><td${corLucro(x.lucro)}>${fmt.moeda(x.lucro)}</td>
        <td${corLucro(x.margem)}>${textoMargem(x.margem)}</td><td class="esq">${faixa(x)}</td></tr>`).join("")}</tbody>
      <tfoot><tr><td class="esq">Total</td><td>${fmt.moeda(t.faturamento)}</td><td${corLucro(t.lucro)}>${fmt.moeda(t.lucro)}</td>
        <td${corLucro(t.margem)}>${textoMargem(t.margem)}</td><td></td></tr></tfoot>
    </table></div>` : "";
  const meses = `
    <div><h4>Mês a mês${varios ? " (a soma)" : ""}</h4>
      <div class="tabela-rolagem"><table class="dados cr-serasa-tab">
        <thead><tr><th class="esq">Mês</th><th>Faturamento</th><th>Lucro bruto</th><th>Margem</th></tr></thead>
        <tbody>${r.meses.map((m) => (m.faturamento
          ? `<tr><td class="esq">${mesCurto(m.mes)}</td><td>${fmt.moeda(m.faturamento)}</td>
              <td${corLucro(m.lucro)}>${fmt.moeda(m.lucro)}</td><td${corLucro(m.margem)}>${textoMargem(m.margem)}</td></tr>`
          : `<tr><td class="esq fraco">${mesCurto(m.mes)}</td><td class="fraco" colspan="3">sem venda faturada</td></tr>`)).join("")}</tbody>
      </table></div></div>`;
  const top = r.produtos.slice(0, 10);
  const produtos = `
    <div><h4>Produtos de maior lucro${varios ? " (a soma)" : ""}</h4>
      <div class="tabela-rolagem"><table class="dados cr-serasa-tab">
        <thead><tr><th class="esq">Produto</th><th>Volume</th><th>Faturamento</th><th>Lucro bruto</th></tr></thead>
        <tbody>${top.map((p) => `<tr><td class="esq cr-quebra">${esc(p.nome)}${p.sem_custo ? ' <small class="fraco">sem custo</small>' : ""}</td>
          <td>${fmt.num(p.volume, 1)}</td><td>${fmt.moeda(p.faturamento)}</td>
          <td${corLucro(p.lucro)}>${p.sem_custo && !p.lucro ? "—" : fmt.moeda(p.lucro)}</td></tr>`).join("")}</tbody>
      </table></div>
      ${r.produtos.length > top.length ? `<p class="cr-parecer-nota">Os ${top.length} de maior lucro, de ${fmt.num(r.produtos.length)} produtos.</p>` : ""}</div>`;
  card.innerHTML = cabRentab(sub) + avisos + numeros + porCliente + `<div class="cr-serasa-blocos cr-rentab-blocos">${meses}${produtos}</div>`;
  ligarTooltips(card);
}

// ---------- dados do Serasa (o PDF do Relato PJ, lido no servidor: bi/serasa.py) ----------
const MAX_PDF = 10 * 1024 * 1024;
const SUB_SERASA = "do PDF do Relato – Pessoa Jurídica: a fundação, o score, o histórico de pagamento e as anotações negativas";
const FAIXAS_ATRASO = ["8_15", "16_30", "31_60", "mais_60"];

const cabSerasa = (sub, acoes = "") =>
  `<div class="cartao-cab"><div><h3>${icone("arquivo")}Dados do Serasa</h3><p class="sub">${sub}</p></div>${acoes}</div>`;

function cartaoSerasa(i) {
  return `
  <section class="cartao secao entra cr-serasa" id="cr-serasa" style="--i:${i}">
    ${cabSerasa(SUB_SERASA)}
    <div class="esqueleto" style="height:110px"></div>
  </section>`;
}

function ligarSerasa() {
  const card = document.getElementById("cr-serasa");
  if (!card) return;
  card.addEventListener("click", (e) => {
    if (e.target.closest("[data-enviar-pdf]")) card.querySelector("#cr-serasa-arquivo")?.click();
    const x = e.target.closest("[data-excluir-serasa]");
    if (x) excluirSerasa(Number(x.dataset.excluirSerasa), x);
  });
  card.addEventListener("change", (e) => {
    if (e.target.id !== "cr-serasa-arquivo") return;
    const arquivo = e.target.files?.[0];
    e.target.value = ""; // escolher o mesmo arquivo de novo também conta
    if (arquivo) enviarSerasa(arquivo);
  });
  desenharSerasa(); // a página refeita por um filtro já mostra os do mesmo cliente enquanto lê de novo
  carregarSerasa();
}

async function carregarSerasa() {
  if (!document.getElementById("cr-serasa") || estado.clientes.length !== 1) return;
  const cliente = estado.clientes[0].id, pedido = ++estado.lendoSerasa;
  try {
    const r = await api(`/api/credito/serasa?cliente=${cliente}`);
    if (pedido !== estado.lendoSerasa) return;
    estado.serasa = { ...r, cliente };
  } catch (e) {
    if (pedido !== estado.lendoSerasa) return;
    estado.serasa = { erro: e.message, cliente };
  }
  desenharSerasa();
}

// "há 5 anos e 11 meses" desde uma data (AAAA-MM-DD).
function haQuanto(iso) {
  const [a, m, d] = iso.split("-").map(Number), hoje = new Date();
  const meses = (hoje.getFullYear() - a) * 12 + hoje.getMonth() + 1 - m - (hoje.getDate() < d ? 1 : 0);
  if (meses < 1) return "há menos de um mês";
  const anos = Math.floor(meses / 12), resto = meses % 12;
  const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
  if (!anos) return `há ${plural(meses, "mês", "meses")}`;
  return `há ${plural(anos, "ano", "anos")}${resto ? ` e ${plural(resto, "mês", "meses")}` : ""}`;
}

const idadeConsulta = (dias) => (dias <= 0 ? "hoje" : dias === 1 ? "ontem" : `há ${fmt.num(dias)} dias`);

// AAAA-MM-DD mais n dias, em AAAA-MM-DD.
function somarDias(iso, n) {
  const [a, m, d] = iso.split("-").map(Number), x = new Date(a, m - 1, d + n);
  return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`;
}

// Quando a consulta ao Serasa foi feita (o "Emitido em" do Relato), em destaque: a data, há quanto tempo e se os dados
// ainda valem. validade: os dias que eles valem (Configurar do crédito); naCapa: uma capa registrada, em que vale a idade
// da consulta no dia em que a capa foi registrada; dica: uma frase a mais quando passou da validade.
export function consultaSerasa(x, { validade = null, naCapa = false, dica = "" } = {}) {
  const [dia, horario] = x.emitido_em.split("T");
  const velho = naCapa ? x.desatualizado_na_capa : x.desatualizado;
  const idade = !naCapa ? idadeConsulta(x.idade_dias)
    : x.idade_na_capa <= 0 ? "no mesmo dia da capa" : `${fmt.num(x.idade_na_capa)} dia${x.idade_na_capa === 1 ? "" : "s"} antes da capa`;
  const ate = validade == null ? "" : naCapa ? `validade de ${fmt.num(validade)} dias`
    : `${velho ? "valia até" : "vale até"} ${fmt.data(somarDias(dia, validade))} (${fmt.num(validade)} dias)`;
  return `
    <div class="cr-consulta ${velho ? "ruim" : "bom"}">
      <span class="cr-consulta-ic">${icone("relogio")}</span>
      <div class="cr-consulta-data"><span>Consulta ao Serasa feita em</span><b>${fmt.data(dia)}</b><small>às ${horario.slice(0, 5)}</small></div>
      <div class="cr-consulta-idade"><b>${idade}</b>
        <span class="status ${velho ? "ruim" : "bom"}">${icone(velho ? "alerta" : "certo")}${velho ? "Passou da validade" : "Dentro da validade"}</span>
        ${ate ? `<small>${ate}</small>` : ""}</div>
      ${dica && velho ? `<p class="cr-consulta-dica">${dica}</p>` : ""}
    </div>`;
}

const pctCurto = (v) => fmt.pct(v, Math.abs(v * 100 - Math.round(v * 100)) < 1e-9 ? 0 : 1);
const valorCurto = (v) => (v >= 1e6 ? `${fmt.num(v / 1e6, 1)} mi` : v >= 1e3 ? `${fmt.num(v / 1e3, 1)} mil` : fmt.num(v, 2));

// Uma faixa do Serasa ({de, ate}): "200 a 250", "R$ 6 mil a 6,5 mil", "91% a 93%"; sem valor, "—".
function faixaTexto(x, tipo) {
  if (!x || x.de == null) return "—";
  const f = tipo === "pct" ? pctCurto : tipo === "reais" ? valorCurto : (v) => fmt.num(v);
  const t = x.de === x.ate ? f(x.de) : `${f(x.de)} a ${f(x.ate)}`;
  return tipo === "reais" ? `R$ ${t}` : t;
}

// Pontual é verde; uma faixa de atraso com algum título (ou valor), vermelha; o resto (à vista, total) fica neutro.
function corFaixa(chave, x) {
  if (chave === "pontual") return "bom";
  return FAIXAS_ATRASO.includes(chave) && (x?.ate || 0) > 0 ? "ruim" : "";
}

// Os dados de um envio do Serasa. topo: a empresa, a fundação, o score e a recomendação (na capa registrada eles já são
// itens da capa e ficam de fora; o aviso do Serasa fica).
export function corpoSerasa(x, { topo = true } = {}) {
  const sc = x.score;
  const numeros = `${topo ? `
    <div class="cr-parecer-numeros cr-serasa-topo">
      ${numero("Empresa no relatório", esc(x.razao_social || x.nome_fantasia || "—"),
        `CNPJ ${esc(x.cnpj)}${x.nome_fantasia && x.razao_social ? ` · ${esc(x.nome_fantasia)}` : ""}`)}
      ${numero("Fundação", x.fundacao ? fmt.data(x.fundacao) : "—", x.fundacao ? haQuanto(x.fundacao) : "não veio no relatório")}
      ${numero("Score", sc ? `${fmt.num(sc.valor)} <small class="cr-de">de 1000</small>` : "—",
        sc ? [sc.probabilidade != null ? `probabilidade de inadimplência ${fmt.pct(sc.probabilidade, 2)}` : "",
          sc.risco ? `risco ${esc(sc.risco.toLowerCase())}` : ""].filter(Boolean).join(" · ") : "não veio no relatório")}
      ${sc?.recomendacao ? numero("Recomendação do Serasa", esc(sc.recomendacao.texto), "nas práticas de mercado") : ""}
    </div>` : ""}
    ${sc?.alerta ? `<p class="cr-bloqueio cr-serasa-alerta">${icone("alerta")}<span><b>Aviso do Serasa:</b> ${esc(sc.alerta)}</span></p>` : ""}`;
  // O histórico de pagamento numa tabela só: os títulos por faixa e a pontualidade em R$ têm as mesmas faixas (a
  // pontualidade traz também o total do mês).
  const porFaixa = new Map(x.faixas.map((f) => [f.chave, f]));
  const emReais = new Map(x.pontualidade.map((f) => [f.chave, f]));
  const chaves = [...new Set([...porFaixa.keys(), ...emReais.keys()])];
  const historico = chaves.length ? `
    <div class="tabela-rolagem"><table class="dados cr-serasa-tab">
      <thead>
        <tr><th class="esq" rowspan="2">Faixa</th><th colspan="2" class="cr-grupo">Títulos</th><th colspan="3" class="cr-grupo">Em R$</th></tr>
        <tr><th>Quantidade</th><th>%</th><th>Total</th><th>Médio</th><th>%</th></tr>
      </thead>
      <tbody>${chaves.map((k) => {
        const t = porFaixa.get(k), r = emReais.get(k);
        const cor = k === "total_mes" ? "cr-serasa-total" : corFaixa(k, t?.quantidade?.de != null ? t.quantidade : t?.percentual || r?.total);
        return `<tr class="${cor}"><td class="esq">${esc((t || r).rotulo)}</td>
          <td>${t ? faixaTexto(t.quantidade, "num") : ""}</td><td>${t ? faixaTexto(t.percentual, "pct") : ""}</td>
          <td>${r ? faixaTexto(r.total, "reais") : "—"}</td><td>${r ? faixaTexto(r.medio, "reais") : "—"}</td>
          <td>${r ? faixaTexto(r.percentual, "pct") : "—"}</td></tr>`;
      }).join("")}</tbody></table></div>`
    : `<p class="cr-hist-vazio">O Serasa não tem histórico de pagamento desta empresa (as faixas e a pontualidade vieram vazias no relatório).</p>`;
  const ocorrencias = x.anotacoes.filter((a) => a.quantidade !== 0);
  // O total das ocorrências; com alguma linha que não deu para ler, só quantos tipos têm ocorrência.
  const lidas = ocorrencias.every((a) => a.quantidade != null && a.valor != null);
  const qtd = ocorrencias.reduce((s, a) => s + (a.quantidade || 0), 0);
  const total = ocorrencias.reduce((s, a) => s + (a.valor || 0), 0);
  const resumoAnot = !ocorrencias.length ? `<span class="status bom">${icone("certo")}Nada consta</span>`
    : `<span class="status ruim">${icone("alerta")}${lidas
      ? `${fmt.num(qtd)} ocorrência${qtd === 1 ? "" : "s"} · ${fmt.moeda2(total)}`
      : `${ocorrencias.length} tipo${ocorrencias.length === 1 ? "" : "s"} com ocorrência`}</span>`;
  const anotacoes = `
    <table class="dados cr-serasa-tab cr-serasa-anot"><thead><tr><th class="esq">Tipo</th><th>Quantidade</th><th>Valor</th></tr></thead>
      <tbody>${x.anotacoes.map((a) => a.quantidade === 0
        ? `<tr class="bom"><td class="esq">${esc(a.rotulo)}</td><td colspan="2">nada consta</td></tr>`
        : a.quantidade == null && a.valor == null
          ? `<tr class="ruim"><td class="esq">${esc(a.rotulo)}</td><td colspan="2" class="cr-quebra">${a.texto ? `não deu para ler (“${esc(a.texto)}”)` : "não veio no relatório"}: confira no PDF</td></tr>`
          : `<tr class="ruim"><td class="esq">${esc(a.rotulo)}</td><td>${a.quantidade == null ? "?" : fmt.num(a.quantidade)}</td>
              <td>${a.valor == null ? "?" : fmt.moeda2(a.valor)}</td></tr>`).join("")}</tbody></table>`;
  // O histórico vazio já tem o aviso dele; aqui, o resto que faltou (fundação, score).
  const outros = x.faltou.filter((f) => !["títulos por faixa", "pontualidade em R$"].includes(f));
  const faltou = outros.length ? `<p class="cr-parecer-nota">Não veio no relatório: ${esc(outros.join(", "))}.</p>` : "";
  return `${numeros}
    <div class="cr-serasa-blocos">
      <div><h4>Histórico de pagamento comercial</h4>${historico}</div>
      <div><h4>Anotações negativas ${resumoAnot}</h4>${anotacoes}</div>
    </div>${faltou}`;
}

function anterioresSerasa(lista) {
  if (!lista.length) return "";
  return `
    <details class="cr-hist-numeros cr-serasa-anteriores"><summary>Envios anteriores (${lista.length})</summary>
      <ul>${lista.map((x) => {
        const ocorr = x.anotacoes.filter((a) => a.quantidade !== 0).length;
        return `<li><span><b>Consulta de ${fmt.dataHora(x.emitido_em)}</b> · score ${x.score ? fmt.num(x.score.valor) : "—"} ·
          <span class="${ocorr ? "cr-v-ruim" : "cr-v-bom"}">${ocorr ? `anotações em ${ocorr} tipo${ocorr === 1 ? "" : "s"}` : "nada consta"}</span>
          <small>enviada em ${fmt.dataHora(x.enviado_em)} por ${esc(x.enviado_por)}</small></span>
          ${x.pode_excluir ? `<button type="button" class="btn perigo cr-hist-excluir" data-excluir-serasa="${x.id}"
            aria-label="Excluir a consulta de ${fmt.dataHora(x.emitido_em)}">${icone("lixeira")}Excluir</button>` : ""}</li>`;
      }).join("")}</ul>
    </details>`;
}

function desenharSerasa() {
  const card = document.getElementById("cr-serasa"), s = estado.serasa;
  if (!card || !s || estado.clientes.length !== 1 || s.cliente !== estado.clientes[0].id) return;
  const arquivo = `<input type="file" id="cr-serasa-arquivo" accept="application/pdf,.pdf" hidden>`;
  if (s.erro) {
    card.innerHTML = cabSerasa(SUB_SERASA) + `<div class="aviso">${icone("alerta")}<span>Não foi possível ler os dados do Serasa: ${esc(s.erro)}</span></div>`;
    return;
  }
  if (!s.ativo) {
    card.innerHTML = cabSerasa(SUB_SERASA) + `<div class="aviso">${icone("info")}<span>${esc(s.aviso)}</span></div>`;
    return;
  }
  const enviando = estado.enviandoSerasa;
  const botao = (rotulo) => `<button type="button" class="btn${s.atual ? "" : " primario"}" data-enviar-pdf${enviando ? " disabled" : ""}>
    ${icone("arquivo")}${enviando ? "Lendo o PDF…" : rotulo}</button>`;
  const x = s.atual;
  if (!x) {
    card.innerHTML = cabSerasa(SUB_SERASA, `<div class="cr-serasa-acoes">${botao("Enviar PDF")}</div>`) + `
      <p class="cr-hist-vazio">Nenhum dado do Serasa para este cliente. Envie o PDF do Relato – Pessoa Jurídica: o painel
        guarda só a fundação, o score, o histórico de pagamento e as anotações negativas; o PDF não fica guardado.</p>${arquivo}`;
    return;
  }
  const acoes = `<div class="cr-serasa-acoes">${botao("Enviar PDF novo")}
    ${x.pode_excluir ? `<button type="button" class="btn perigo" data-excluir-serasa="${x.id}">${icone("lixeira")}Excluir</button>` : ""}</div>`;
  const sub = `PDF enviado ao painel em ${fmt.dataHora(x.enviado_em)} por ${esc(x.enviado_por)}${x.do_cadastro ? " na capa de um cadastro novo" : ""}`;
  card.innerHTML = cabSerasa(sub, acoes)
    + consultaSerasa(x, { validade: s.validade_dias, dica: "Se puder, envie um PDF novo do Serasa." })
    + corpoSerasa(x) + anterioresSerasa(s.anteriores) + arquivo;
}

async function enviarSerasa(arquivo, confirmar = false) {
  const s = estado.serasa, cliente = estado.clientes.length === 1 ? estado.clientes[0].id : null;
  if (!cliente || !s?.ativo || s.cliente !== cliente) return;
  if (arquivo.size > MAX_PDF) { toast("O arquivo passou de 10 MB.", "erro"); return; }
  estado.enviandoSerasa = true;
  desenharSerasa();
  try {
    const r = await api(`/api/credito/serasa?cliente=${cliente}${confirmar ? "&confirmar=1" : ""}`,
      { method: "POST", headers: { "Content-Type": "application/pdf" }, body: arquivo });
    if (r.confirmar) { // o nome do relatório não bate com o do cliente
      if (confirm(r.confirmar)) return await enviarSerasa(arquivo, true);
      return;
    }
    if (estado.clientes[0]?.id === cliente) estado.serasa = { ...r, cliente };
    toast(r.ja_existia ? "Este PDF já estava gravado para o cliente." : "Dados do Serasa gravados.");
  } catch (e) {
    toast(e.message, "erro");
  } finally {
    estado.enviandoSerasa = false;
    desenharSerasa();
  }
}

async function excluirSerasa(id, botao) {
  if (!confirm("Excluir estes dados do Serasa? Eles saem desta página e das próximas reanálises.")) return;
  const cliente = estado.serasa?.cliente;
  botao.disabled = true;
  try {
    const r = await api("/api/credito/serasa/excluir", { json: { id, cliente: estado.serasa?.cliente } });
    estado.serasa = { ...r, cliente };
    desenharSerasa();
    toast("Dados do Serasa excluídos.");
  } catch (e) {
    toast(e.message, "erro");
    botao.disabled = false;
  }
}

// ---------- parecer de um limite novo (a regra é do servidor: Credito.analisar) ----------
// "Com ressalvas" ainda é indicado: verde, com o ícone de alerta; os critérios de atenção é que ficam vermelhos.
const PARECER = {
  indicado: { rotulo: "Indicado", classe: "bom", icone: "certo" },
  ressalvas: { rotulo: "Indicado com ressalvas", classe: "bom", icone: "alerta" },
  nao_indicado: { rotulo: "Não indicado", classe: "ruim", icone: "x" },
};
const ICONE_CRITERIO = { ok: "certo", atencao: "alerta", bloqueio: "x" };
const vezes = (v) => `${fmt.num(v, 1)}×`;
const numero = (rotulo, valor, sub = "") => `<div><span>${rotulo}</span><b>${valor}</b>${sub ? `<small>${sub}</small>` : ""}</div>`;

// "80.000", "80.000,50", "R$ 80000" ou "80000.5" -> número; null quando não é um valor positivo (zero: aceita 0).
function lerValor(texto, zero = false) {
  let s = String(texto || "").replace(/[^\d.,]/g, "");
  if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
  else if (!/^\d+\.\d{1,2}$/.test(s)) s = s.replace(/\./g, ""); // ponto de milhar, não de centavos
  const v = Number(s);
  return s && Number.isFinite(v) && (v > 0 || (zero && v === 0)) ? v : null;
}

function cartaoAnalise(d, i) {
  const c = d.clientes[0];
  const inicial = estado.limite ?? (c.limite > 0 ? c.limite : null);
  return `
  <section class="cartao secao entra cr-analise" style="--i:${i}">
    <div class="cartao-cab">
      <div><h3>${icone("escudo")}Analisar novo limite</h3>
        <p class="sub">Digite o limite total que o cliente vai ter. A análise usa todo o histórico dele, de qualquer vendedor, sem os filtros de mês, ano e vendedor. Depois do parecer, registre o que foi liberado.</p></div>
    </div>
    <form class="cr-analise-form" id="cr-analise-form" novalidate>
      <label class="campo sem-seta"><span class="ic-campo">${icone("moeda")}</span>
        <input type="text" id="cr-limite" inputmode="decimal" autocomplete="off" spellcheck="false" placeholder="Limite pedido, em R$"
          aria-label="Limite total pedido, em reais" value="${inicial ? fmt.num(inicial, 2) : ""}"></label>
      <button class="btn primario" type="submit">${icone("escudo")}Analisar</button>
      <span class="cr-analise-atual">limite de hoje: <b>${c.limite > 0 ? fmt.moeda2(c.limite) : "sem limite no cadastro"}</b></span>
    </form>
    <div id="cr-analise-resultado" aria-live="polite"></div>
  </section>`;
}

function ligarAnalise() {
  const form = document.getElementById("cr-analise-form");
  if (!form) return;
  const campo = form.querySelector("#cr-limite");
  const pedir = (v) => {
    estado.limite = v;
    campo.value = fmt.num(v, 2);
    atualizarUrl();
    analisar();
  };
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const v = lerValor(campo.value);
    if (!v) {
      toast("Digite o limite total pedido, em reais.", "erro");
      campo.focus();
      return;
    }
    pedir(v);
  });
  const resultado = document.getElementById("cr-analise-resultado");
  // "Analisar R$ X": o limite sugerido vira o pedido
  resultado.addEventListener("click", (e) => {
    const b = e.target.closest("[data-usar]");
    if (b) pedir(Number(b.dataset.usar));
  });
  // O registro da reanálise, que fica dentro do parecer (e é refeito com ele).
  resultado.addEventListener("input", (e) => {
    const f = e.target.closest("#cr-registro-form");
    if (!f) return;
    const digitou = e.target.name === "liberado" || estado.rascunho?.digitou;
    estado.rascunho = { cliente: estado.parecer?.cliente.id, liberado: f.liberado.value, prazo: f.prazo.value,
      justificativa: f.justificativa.value, digitou };
    resumoRegistro();
  });
  resultado.addEventListener("submit", (e) => {
    if (e.target.id !== "cr-registro-form") return;
    e.preventDefault();
    // qual dos botões: registrar e gravar no ERP (só registrar, para quem não pode gravar), ou um dos três de liberar
    // temporariamente
    const acao = e.submitter?.value;
    if (TEMPORARIA[acao]) liberarTemporaria(e.target, TEMPORARIA[acao]);
    else registrar(e.target, acao === "gravar");
  });
  if (estado.limite) analisar(); // veio do link ou deste navegador
}

async function analisar() {
  const alvo = document.getElementById("cr-analise-resultado");
  if (!alvo || estado.clientes.length !== 1 || !estado.limite) return;
  const pedido = ++estado.analise;
  if (alvo.childElementCount) alvo.classList.add("recarregando");
  else alvo.innerHTML = `<div class="esqueleto" style="height:240px"></div>`;
  try {
    const a = await api(`/api/credito/analise?cliente=${estado.clientes[0].id}&limite=${estado.limite}`);
    if (pedido !== estado.analise) return;
    estado.parecer = a;
    alvo.innerHTML = parecer(a);
    desenharRegistro();
  } catch (e) {
    if (pedido !== estado.analise) return;
    alvo.innerHTML = `<div class="aviso">${icone("alerta")}<span>Não foi possível analisar: ${esc(e.message)}</span></div>`;
  } finally {
    if (pedido === estado.analise) alvo.classList.remove("recarregando");
  }
}

function sugestao(a) {
  const n = a.numeros, r = a.regra;
  if (a.limite_sugerido == null) return "";
  const base = `${r.folga_ok}× o maior saldo em aberto dos últimos 12 meses (${fmt.moeda(n.maior_saldo)})`;
  if (a.limite_sugerido <= n.limite_atual) {
    return `<div class="cr-sugerido">${icone("info")}<p>O limite de hoje (${fmt.moeda(n.limite_atual)}) já cobre o que o
      histórico sustenta: ${fmt.moeda(a.limite_sugerido)}, ${base}.</p></div>`;
  }
  const outro = Math.abs(a.limite_sugerido - a.pedido) >= 0.01;
  return `<div class="cr-sugerido">${icone("info")}<p>O histórico sustenta um limite de até <b>${fmt.moeda(a.limite_sugerido)}</b>:
    ${base}, arredondado para cima.</p>
    ${outro ? `<button type="button" class="btn" data-usar="${a.limite_sugerido}">Analisar ${fmt.moeda(a.limite_sugerido)}</button>` : ""}</div>`;
}

function parecer(a) {
  const p = PARECER[a.parecer], n = a.numeros;
  const variacao = n.limite_atual > 0 ? a.pedido / n.limite_atual - 1 : null;
  const comparado = variacao == null ? "hoje sem limite no cadastro"
    : Math.abs(variacao) < 0.0005 ? "o mesmo de hoje"
    : `${variacao > 0 ? "+" : "−"}${fmt.pct(Math.abs(variacao), 0)} sobre o de hoje (${fmt.moeda(n.limite_atual)})`;
  const b = a.cliente.bloqueio; // a regra não olha o bloqueio no ERP: ele só aparece ao lado
  const bloqueio = b?.bloqueado ? `<p class="cr-erp ruim cr-erp-bloqueio">${icone("cadeado")}<span><b>O cliente está
    bloqueado no ERP${b.data ? ` desde ${fmt.data(b.data)}` : ""}.</b> O parecer olha só os números dos títulos: confira o motivo
    do bloqueio${b.observacao ? ` (<span class="cr-obs">${esc(b.observacao)}</span>)` : ""} antes de liberar.</span></p>` : "";
  return `
  <div class="cr-parecer ${p.classe} entra" style="--i:0">
    <div class="cr-parecer-cab">
      <span class="status ${p.classe}">${icone(p.icone)}${p.rotulo}</span>
      <span class="cr-parecer-pedido">limite pedido <b>${fmt.moeda2(a.pedido)}</b> · ${comparado}</span>
    </div>
    ${bloqueio}
    <ul class="cr-criterios">${a.criterios.map((c) => `
      <li class="${c.status}"><span class="cr-crit-ic">${icone(ICONE_CRITERIO[c.status])}</span>
        <div><b>${esc(c.titulo)}</b><span>${esc(c.detalhe)}</span></div></li>`).join("")}
    </ul>
    ${sugestao(a)}
    <div class="cr-parecer-numeros">
      ${numero("Maior saldo em aberto (12 meses)", fmt.moeda(n.maior_saldo),
        n.maior_saldo_em ? `em ${fmt.data(n.maior_saldo_em)}` : "")}
      ${numero("Limite pedido ÷ maior saldo", n.pedido_vezes_maior_saldo == null ? "—" : vezes(n.pedido_vezes_maior_saldo))}
      ${numero("Compras por mês (12 meses)", fmt.moeda(n.compras_mes))}
      ${numero("Prazo real", n.prazo_real == null ? "—" : `${fmt.num(n.prazo_real)} dias`,
        n.prazo_real == null ? "" : "mediana entre a emissão e o vencimento")}
      ${numero("Em aberto hoje", fmt.moeda(n.em_aberto),
        `${fmt.num(n.qtd_abertos)} título${n.qtd_abertos === 1 ? "" : "s"}, menos as parcelas pagas`)}
    </div>
    ${(a.avisos || []).map((x) => `<div class="aviso">${icone("alerta")}<span>${esc(x)}</span></div>`).join("")}
    <p class="cr-parecer-nota">Regra fixa da página, sem IA: os mesmos dados dão sempre a mesma resposta. Dados até
      ${fmt.data(a.hoje)}. A decisão final é de quem libera o crédito.</p>
    <div class="cr-registro" id="cr-registro"></div>
  </div>`;
}

// ---------- reanálise: registrar a decisão e as anteriores (bi/reanalise.py) ----------
const DECISAO = { primeiro_limite: "Primeiro limite", aumentou: "Aumento", manteve: "Manteve o limite", reduziu: "Redução",
  cortou: "Cortou o crédito" };

function cartaoReanalises(i) {
  return `
  <section class="cartao secao entra cr-historico" id="cr-reanalises" style="--i:${i}">
    <div class="cartao-cab"><div><h3>${icone("caderneta")}Reanálises deste cliente</h3>
      <p class="sub">o limite e o prazo liberados em cada reanálise, com a justificativa</p></div></div>
    <div class="esqueleto" style="height:72px"></div>
  </section>`;
}

function ligarReanalises() {
  const card = document.getElementById("cr-reanalises");
  if (!card) return;
  card.addEventListener("click", (e) => {
    const b = e.target.closest("[data-excluir]");
    if (b) excluirReanalise(Number(b.dataset.excluir), b);
    const g = e.target.closest("[data-gravar]");
    if (g) gravarNoErp(g);
    const l = e.target.closest("[data-lib-voltar], [data-lib-resolver]"); // a liberação temporária em aberto
    if (!l) return;
    if (l.matches("[data-lib-voltar]")) voltarLiberacao(l);
    else resolverLiberacao(l);
  });
  desenharHistorico(); // a página refeita por um filtro já mostra as do mesmo cliente enquanto lê de novo
  carregarReanalises();
}

async function carregarReanalises() {
  if (!document.getElementById("cr-reanalises") || estado.clientes.length !== 1) return;
  const cliente = estado.clientes[0].id, pedido = ++estado.historico;
  try {
    const r = await api(`/api/credito/reanalises?cliente=${cliente}`);
    if (pedido !== estado.historico) return;
    estado.reanalises = { ...r, cliente };
  } catch (e) {
    if (pedido !== estado.historico) return;
    estado.reanalises = { erro: e.message, cliente };
  }
  desenharHistorico();
  desenharRegistro();
}

// ---------- a gravação do limite e do prazo no ERP (bi/gravacao.py) ----------
// A decisão mais recente do cliente (reanálise ou capa) contra o que se sabe do cadastro do ERP, e, para quem o
// administrador marcou em Configurar, o botão que manda gravar. As regras são do servidor: aqui só se mostra.
function blocoErp(r) {
  const g = r.gravacao, lista = r.reanalises || [];
  if (!g) return lista.length ? situacaoErp(lista[0]) : ""; // o servidor ainda não manda a gravação
  const d = g.decisao, u = g.ultimo;
  if (!d) return "";
  // do que o coletor respondeu vem o que se sabe do cadastro (quando não é da leitura): gravado, ja_estava ou recusado
  const resposta = g.erp.resposta ?? u?.situacao, por = g.erp.por ?? u?.pedido_por;
  const dec = `${fmt.moeda2(d.limite)} · ${esc(d.prazo)}`;
  const erp = `${fmt.moeda2(g.erp.limite)} · ${esc(g.erp.prazo || "sem prazo")}`;
  if (g.situacao === "gravando") {
    return `<p class="cr-erp cr-erp-gravando" role="status">${icone("relogio")}<span>Gravando no ERP <b>${dec}</b>, a pedido de
      ${esc(u.pedido_por)} (${fmt.dataHora(u.pedido_em)}). ${u.tentativas
        ? "O cadastro do cliente estava em uso no ERP naquele instante; o coletor está tentando de novo."
        : "O coletor grava em até 20 segundos."}</span></p>`;
  }
  if (g.situacao === "igual") {
    let texto;
    if (g.erp.fonte === "coletor" && resposta === "gravado") {
      texto = `Gravado no ERP pelo painel em ${fmt.dataHora(g.erp.em)}, a pedido de ${esc(por)}: <b>${dec}</b>. A próxima leitura do ERP confirma.`;
    } else if (g.erp.fonte === "coletor") {
      texto = `O cadastro do ERP já estava com <b>${dec}</b> quando o coletor conferiu, em ${fmt.dataHora(g.erp.em)}. Nada precisou ser gravado.`;
    } else {
      texto = `O cadastro do ERP já está com o limite e o prazo da última decisão.${g.gravada
        ? ` Gravado pelo painel em ${fmt.dataHora(g.gravada.em)}, a pedido de ${esc(g.gravada.por)}.` : ""}`;
    }
    return `<p class="cr-erp bom">${icone("certo")}<span>${texto}</span></p>`;
  }
  // de onde se sabe como o cadastro está: da última leitura; do que o coletor achou ao recusar um pedido (alguém mudou lá
  // depois da leitura); ou do que o próprio painel gravou (ou achou já gravado) depois da leitura
  const mudouLa = g.erp.fonte === "coletor" && resposta === "recusado";
  const doPainel = g.erp.fonte === "coletor" && !mudouLa
    ? ` (${resposta === "gravado" ? "gravado pelo painel" : "conferido pelo coletor"} em ${fmt.dataHora(g.erp.em)})` : "";
  const partes = [mudouLa
    ? `O cadastro do ERP mudou depois da última leitura: está com <b>${erp}</b>, diferente da última decisão (${dec}).`
    : `O cadastro do ERP está com <b>${erp}</b>${doPainel}, diferente da última decisão (${dec}).`];
  if (g.desfeita) partes.push(`O painel gravou esta decisão em ${fmt.dataHora(g.gravada.em)}; depois disso o cadastro foi mudado no ERP.`);
  if (u?.da_decisao && ["recusado", "falhou", "expirado"].includes(u.situacao) && u.codigo !== "mudou") {
    partes.push(`A gravação pedida em ${fmt.dataHora(u.pedido_em)} não foi feita: ${esc(u.erro || "o coletor não disse o motivo")}.`);
  }
  let acao = "";
  if (g.pode && g.motivo) acao = `<small class="cr-erp-motivo">Não dá para gravar agora: ${esc(g.motivo)}.</small>`;
  else if (g.pode) {
    acao = `<button type="button" class="btn primario cr-erp-gravar" data-gravar>${icone("disco")}${mudouLa ? "Gravar mesmo assim" : "Gravar no ERP"}</button>`;
  }
  return `<div class="cr-erp ruim cr-erp-acao">${icone("alerta")}<span>${partes.join(" ")}</span>${acao}</div>`;
}

// De quanto em quanto tempo a página pergunta de novo (null = não precisa): a cada 2,5 segundos enquanto o coletor não
// responde a um pedido; com uma liberação temporária em vigor, na hora de ela voltar e, se atrasar, a cada 30 segundos.
function esperaDaVigia(r) {
  const x = r?.liberacoes?.ativa;
  if (r?.gravacao?.situacao === "gravando" || ["gravando", "voltando"].includes(x?.situacao)) return 2500;
  if (x?.situacao !== "em_vigor") return null;
  return Math.min(Math.max(new Date(x.volta_em).getTime() - Date.now() + 25000, 30000), 2 ** 31 - 1);
}

// Enquanto o coletor não responde, a página pergunta de novo (só a parte das reanálises; o formulário de registro, que
// a pessoa pode estar preenchendo, fica como está).
function vigiarGravacao() {
  clearTimeout(estado.vigia);
  const r = estado.reanalises, espera = esperaDaVigia(r);
  if (espera == null || !document.getElementById("cr-reanalises")) return;
  estado.vigia = setTimeout(async () => {
    const atual = estado.reanalises;
    if (atual !== r || !document.getElementById("cr-reanalises") || estado.clientes.length !== 1
      || estado.clientes[0].id !== r.cliente) return;
    try {
      const novo = await api(`/api/credito/reanalises?cliente=${r.cliente}`);
      if (estado.reanalises !== r) return; // a pessoa mudou de cliente ou registrou outra coisa enquanto isso
      estado.reanalises = { ...novo, cliente: r.cliente, chave: r.chave };
      const g = novo.gravacao, u = g?.ultimo;
      // o pedido que andou era o de uma decisão definitiva (que, gravada, encerra a liberação temporária em aberto) ou
      // o de uma liberação: aí o aviso é o dela
      const definitiva = r.gravacao?.situacao === "gravando" && r.gravacao.ultimo?.da_decisao;
      const acabou = definitiva && r.liberacoes?.ativa && !novo.liberacoes?.ativa ? " A liberação temporária foi encerrada: o cadastro não volta sozinho ao valor de antes." : "";
      if (!definitiva && avisarLiberacao(r.liberacoes?.ativa, novo)) { /* já avisou */ }
      else if (r.gravacao?.situacao === "gravando" && g?.situacao !== "gravando" && u) {
        if (u.situacao === "gravado") toast(`Limite e prazo gravados no ERP.${acabou}`);
        else if (u.situacao === "ja_estava") toast(`O cadastro do ERP já estava com esse limite e esse prazo.${acabou}`);
        else toast(u.codigo === "mudou" ? "Não gravado: o cadastro mudou no ERP. Veja como ele está agora."
          : `Não gravado: ${u.erro || "o coletor não atendeu"}.`, "erro");
      }
    } catch { /* o site não respondeu agora: tenta de novo na próxima volta */ }
    desenharHistorico();
  }, espera);
}

async function gravarNoErp(botao) {
  const r = estado.reanalises, g = r?.gravacao, d = g?.decisao;
  if (!d) return;
  const antes = `${fmt.moeda2(g.erp.limite)} · ${g.erp.prazo || "sem prazo"}`, depois = `${fmt.moeda2(d.limite)} · ${d.prazo}`;
  if (!confirm(`Gravar no cadastro do ERP?\n\n${r.cadastro.nome} (código ${r.cliente})\n\nHoje no ERP: ${antes}\nVai ficar: ${depois}\n\nVale na hora para os próximos pedidos do cliente.`)) return;
  botao.disabled = true;
  try {
    const novo = await api("/api/credito/gravar", { json: { cliente: r.cliente, origem: d.origem, id: d.id,
      limite_visto: g.erp.limite, prazo_visto: g.erp.prazo } });
    if (estado.reanalises !== r) return;
    estado.reanalises = { ...novo, cliente: r.cliente, chave: r.chave };
    desenharHistorico();
    toast("Pedido enviado ao coletor. Ele grava em até 20 segundos.");
  } catch (e) {
    toast(e.message, "erro");
    if (estado.reanalises === r) carregarReanalises(); // o cadastro ou a decisão mudou: mostra como está agora
  }
}

// A última reanálise contra o cadastro de hoje do ERP: o que a página mostrava antes de a gravação existir (segue para
// quando o servidor não manda a parte da gravação).
function situacaoErp(x) {
  const e = x.erp;
  if (!e) return "";
  if (e.situacao === "aplicado") {
    return `<p class="cr-erp bom">${icone("certo")}<span>O cadastro do ERP já está com o limite e o prazo da última reanálise.</span></p>`;
  }
  if (e.situacao === "aguardando") {
    return `<p class="cr-erp">${icone("relogio")}<span>A última reanálise foi registrada com os dados de agora: o cadastro do ERP aparece na próxima atualização.</span></p>`;
  }
  return `<p class="cr-erp ruim">${icone("alerta")}<span>O cadastro do ERP está com <b>${fmt.moeda2(e.limite)} · ${esc(e.prazo || "sem prazo")}</b>,
    diferente da última reanálise (${fmt.moeda2(x.limite_liberado)} · ${esc(x.prazo_liberado)}).</span></p>`;
}

function itemReanalise(x) {
  const p = PARECER[x.parecer], n = x.numeros, v = x.decisao.variacao_limite;
  const tipo = DECISAO[x.decisao.limite] + (v != null && Math.abs(v) >= 0.0005 ? ` ${v > 0 ? "+" : "−"}${fmt.pct(Math.abs(v), 0)}` : "");
  const prazo = x.prazo_antes === x.prazo_liberado ? `prazo ${esc(x.prazo_liberado)}`
    : `prazo ${esc(x.prazo_antes || "não informado")} → <b>${esc(x.prazo_liberado)}</b>`;
  const liberado = x.parecer_liberado && x.parecer_liberado !== x.parecer
    ? ` · para o liberado: ${PARECER[x.parecer_liberado].rotulo.toLowerCase()}` : "";
  return `
  <li class="cr-hist-item">
    <div class="cr-hist-cab">
      <span class="cr-hist-quando"><b>${fmt.dataHora(x.feita_em)}</b> · ${esc(x.feita_por)}</span>
      <span class="cr-hist-tipo">${tipo}</span>
      <span class="status ${p.classe}" title="Parecer da regra para o limite pedido">${icone(p.icone)}${p.rotulo}</span>
      ${x.bloqueio ? `<span class="status ruim" title="Registrada pelo administrador dentro do prazo mínimo: ${esc(x.bloqueio)}">${icone("cadeado")}passou do bloqueio</span>` : ""}
      ${x.pode_excluir ? `<button type="button" class="btn perigo cr-hist-excluir" data-excluir="${x.id}"
        aria-label="Excluir a reanálise de ${fmt.dataHora(x.feita_em)}">${icone("lixeira")}Excluir</button>` : ""}
    </div>
    <p class="cr-hist-valores"><span>Limite ${fmt.moeda2(x.limite_antes)} → <b>${fmt.moeda2(x.limite_liberado)}</b></span>
      <span>${prazo}</span>
      <small>pedido ${fmt.moeda2(x.limite_pedido)}${x.limite_sugerido != null ? ` · a regra sugeria ${fmt.moeda2(x.limite_sugerido)}` : ""}${liberado}</small></p>
    <p class="cr-hist-just">${esc(x.justificativa)}</p>
    <details class="cr-hist-numeros"><summary>Ver os números do dia</summary>
      <div class="cr-parecer-numeros">
        ${numero("Compras (todo o histórico)", fmt.moeda(n.compras_valor),
          `${fmt.num(n.compras_qtd)} títulos${n.meses_cliente == null ? "" : ` · cliente há ${fmt.num(n.meses_cliente)} meses`}`)}
        ${numero("Pontualidade (12 meses)", fmt.pct(n.pontualidade_12m), `em todo o histórico: ${fmt.pct(n.pontualidade)}`)}
        ${numero("Compras por mês (12 meses)", fmt.moeda(n.compras_mes_12m))}
        ${numero("Maior saldo em aberto (12 meses)", fmt.moeda(n.maior_saldo_12m))}
        ${numero("Em aberto", fmt.moeda(n.em_aberto), n.uso_do_limite == null ? "" : `${fmt.pct(n.uso_do_limite, 0)} do limite de antes`)}
        ${numero("Inadimplência", fmt.moeda(n.inadimplencia))}
        ${numero("Prazo real (12 meses)", n.prazo_real_12m == null ? "—" : `${fmt.num(n.prazo_real_12m)} dias`)}
      </div>
      <p class="cr-parecer-nota">Dados até ${fmt.dataHora(x.dados_ate)}.</p>
    </details>
  </li>`;
}

// ---------- a capa de análise de crédito (bi/capa_credito.py; o formulário fica em capacredito.js) ----------
// A situação no ERP: na página do cliente, contra o cadastro dele; na lista das capas, a reanálise pelo cliente dela e o
// cadastro novo pelo CNPJ (também quando o cliente ainda não entrou no ERP, ou o ERP ainda não manda o CNPJ).
function situacaoCapa(x) {
  const e = x.erp;
  if (!e) return "";
  const cliente = () => `<a href="#/credito?c=${e.id}">${esc(e.nome)}</a> (código ${e.id})`;
  let classe = "", ic = "info", texto;
  if (e.situacao === "aplicado") {
    [classe, ic] = ["bom", "certo"];
    texto = `No ERP: ${cliente()}, já com o limite e o prazo concedidos.`;
  } else if (e.situacao === "diferente") {
    [classe, ic] = ["ruim", "alerta"];
    texto = `No ERP: ${cliente()}, com <b>${fmt.moeda2(e.limite)} · ${esc(e.prazo || "sem prazo")}</b>, diferente do concedido. Quem pode gravar no ERP pelo painel grava na página do cliente.`;
  } else if (e.situacao === "fora_do_erp") {
    ic = "relogio";
    texto = "Ainda não está no ERP. Quando o cliente for cadastrado lá, a capa e o Serasa aparecem na página de Crédito dele.";
  } else {
    texto = "O ERP ainda não manda o CNPJ dos clientes: a ligação com o cadastro aparece depois da próxima atualização do computador da empresa.";
  }
  if (e.outros?.length) texto += ` Há mais ${e.outros.length === 1 ? "um código" : `${e.outros.length} códigos`} com este CNPJ (${e.outros.join(", ")}).`;
  return `<p class="cr-erp ${classe}">${icone(ic)}<span>${texto}</span></p>`;
}

// Na página da capa, Editar e Excluir são botões dela; na página do cliente (excluir: false), Editar leva à página da
// capa (#/credito-capa?e=…).
export function itemCapa(x, { excluir = true } = {}) {
  const i = x.indicacao;
  const indicado = i.sem_prazo ? "sem prazo (venda à vista)"
    : `de ${fmt.moeda(i.limite_sugerido)} em ${esc(i.prazo_sugerido)} até ${fmt.moeda(i.limite_maximo)} em ${esc(i.prazo_maximo)}${i.diretoria ? " (acima disso, negociação com a diretoria)" : ""}`;
  const avisos = [x.acima_do_maximo && "limite acima do máximo indicado", !x.prazo_dentro && "prazo além do indicado"].filter(Boolean);
  // à vista ou 01 dia, acima do máximo: o servidor não avisa (venda antecipada, qualquer limite vale); a capa diz o porquê
  const livre = x.antecipada && !i.diretoria && x.limite_concedido > i.limite_maximo + 0.005;
  const capa = x.respostas.map((r) => `<li><span>${esc(r.eixo)}</span><b>${esc(r.rotulo || "—")}</b><em>${r.pontos ?? "—"} de ${r.peso}</em>${r.fonte ? `<small>${esc(r.fonte)}</small>` : ""}</li>`).join("");
  return `
  <li class="cr-hist-item">
    <div class="cr-hist-cab">
      <span class="cr-hist-quando"><b>${fmt.dataHora(x.feita_em)}</b> · ${esc(x.feita_por)}${x.editada_em
        ? ` <small class="cc-editada">· editada em ${fmt.dataHora(x.editada_em)} por ${esc(x.editada_por)}</small>` : ""}</span>
      <span class="cr-hist-tipo">Capa de análise · ${x.tipo === "reanalise" ? "reanálise" : "cadastro novo"}</span>
      <span class="status neutro">${icone("caderneta")}${x.pontos} pontos · ${esc(x.faixa_rotulo)}</span>
      ${x.bloqueio ? `<span class="status ruim" title="Registrada pelo administrador dentro do prazo mínimo: ${esc(x.bloqueio)}">${icone("cadeado")}passou do bloqueio</span>` : ""}
      ${x.pode_editar ? (excluir ? `<button type="button" class="btn cr-hist-excluir" data-editar="${x.id}"
        aria-label="Editar a capa de ${esc(x.cliente)}">${icone("lapis")}Editar</button>`
        : `<a class="btn cr-hist-excluir" href="#/credito-capa?e=${x.id}" aria-label="Editar a capa de ${esc(x.cliente)}">${icone("lapis")}Editar</a>`) : ""}
      ${excluir && x.pode_excluir ? `<button type="button" class="btn perigo cr-hist-excluir" data-excluir="${x.id}"
        aria-label="Excluir a capa de ${esc(x.cliente)}">${icone("lixeira")}Excluir</button>` : ""}
    </div>
    <p class="cr-hist-valores"><span><b>${esc(x.cliente)}</b>${x.id_cliente ? ` · código ${x.id_cliente}` : ""} · CNPJ ${esc(x.cnpj)}</span>
      <span>${x.limite_antes != null ? `Limite ${fmt.moeda2(x.limite_antes)} → ` : "Concedido "}<b>${fmt.moeda2(x.limite_concedido)}</b> · ${x.prazo_antes && x.prazo_antes !== x.prazo_concedido ? `${esc(x.prazo_antes)} → ` : ""}<b>${esc(x.prazo_concedido)}</b>${avisos.length ? ` <span class="cr-v-ruim">(${avisos.join("; ")})</span>` : ""}${livre ? ` <span class="cr-v-bom">(venda antecipada: qualquer limite vale)</span>` : ""}</span>
      <small>porte ${esc(x.porte_nome)} · vendedor ${esc(x.vendedor)} · indicado ${indicado}</small></p>
    ${situacaoCapa(x)}
    <p class="cr-hist-just">${esc(x.justificativa)}</p>
    ${x.observacoes ? `<p class="cr-hist-just cc-obs"><b>Observações:</b> ${esc(x.observacoes)}</p>` : ""}
    <details class="cr-hist-numeros"><summary>Ver a capa</summary><ul class="cc-capa-lista">${capa}</ul>
      ${serasaDaCapa(x.serasa)}</details>
  </li>`;
}

// O Serasa da capa registrada: a consulta em destaque, o histórico de pagamento e as anotações negativas, como na
// página do cliente. Só para ver: os pontos da capa são os dos itens acima.
function serasaDaCapa(s) {
  if (!s?.faixas) return "";
  return `
    <div class="cc-capa-serasa">
      <h4>${icone("arquivo")}Dados do Serasa desta capa <small>só para consulta: não mudam os pontos</small></h4>
      ${consultaSerasa(s, { naCapa: true })}
      ${corpoSerasa(s, { topo: false })}
    </div>`;
}

function desenharHistorico() {
  const card = document.getElementById("cr-reanalises"), r = estado.reanalises;
  if (!card || !r || estado.clientes.length !== 1 || r.cliente !== estado.clientes[0].id) return;
  const lista = r.reanalises || [], capas = r.capas || [], lib = r.liberacoes, libs = lib?.historico || [];
  let corpo;
  if (r.erro) corpo = `<div class="aviso">${icone("alerta")}<span>Não foi possível ler as reanálises: ${esc(r.erro)}</span></div>`;
  else if (!r.ativo) corpo = `<div class="aviso">${icone("info")}<span>${esc(r.aviso)}</span></div>`;
  else {
    // as reanálises pelo parecer, as capas e as liberações temporárias que já acabaram, da mais nova para a mais antiga
    // (excluir uma capa é na página dela)
    const todas = [...lista.map((x) => [x.feita_em, itemReanalise(x)]), ...capas.map((x) => [x.feita_em, itemCapa(x, { excluir: false })]),
      ...libs.map((x) => [x.feita_em, itemLiberacao(x)])].sort((a, b) => (a[0] < b[0] ? 1 : a[0] > b[0] ? -1 : 0));
    // no alto: a liberação temporária em aberto ou a decisão mais recente contra o cadastro do ERP (com uma decisão
    // definitiva sendo gravada por cima da liberação, aparece a gravação dela)
    const definitiva = r.gravacao?.situacao === "gravando" && r.gravacao.ultimo?.da_decisao;
    const topo = lib?.ativa && !definitiva ? blocoLiberacao(r) : blocoErp(r);
    corpo = avisoBloqueio(r.bloqueio) + topo + (todas.length ? `<ol class="cr-hist">${todas.map((x) => x[1]).join("")}</ol>`
      : `<p class="cr-hist-vazio">Nenhuma reanálise registrada para este cliente. Analise um limite e registre a decisão logo abaixo do parecer, ou faça a capa de análise de crédito.</p>`);
  }
  const temporarias = libs.length + (lib?.ativa ? 1 : 0);
  const partes = [lista.length && `${lista.length} reanálise${lista.length === 1 ? "" : "s"} pelo parecer`,
    capas.length && `${capas.length === 1 ? "uma capa" : `${capas.length} capas`} de análise de crédito`,
    temporarias && `${temporarias === 1 ? "uma liberação temporária" : `${temporarias} liberações temporárias`}`].filter(Boolean);
  const sub = partes.length ? `${partes.join(" e ")}, da mais nova para a mais antiga`
    : "o limite e o prazo liberados em cada reanálise, com a justificativa";
  card.innerHTML = `
    <div class="cartao-cab"><div><h3>${icone("caderneta")}Reanálises deste cliente</h3><p class="sub">${sub}</p></div>
      ${r.ativo ? `<a class="btn cr-novo" href="#/credito-capa?c=${r.cliente}" title="A capa de análise de crédito deste cliente, como reanálise">${icone("caderneta")}<span>Fazer a capa de análise</span></a>` : ""}</div>
    ${corpo}`;
  resumoRegistro(); // o botão "Liberar temporariamente" do formulário de registro liga e desliga com a liberação em aberto
  vigiarGravacao();
}

// ---------- liberação temporária de limite e prazo (bi/liberacao.py) ----------
// Só para uma venda: quem pode gravar no ERP libera o limite, o prazo ou os dois, e o painel devolve o valor de antes
// dois dias úteis depois. O pedido são os três botões de liberar temporariamente do formulário de registro da reanálise (apenas
// limite, apenas prazo, limite e prazo), junto de "Registrar reanálise e gravar no ERP"; em "apenas limite" e "apenas
// prazo", o outro campo, se mudar, fica de vez. A que está em aberto e as anteriores aparecem em "Reanálises deste cliente".
// As regras (quem pode, quando volta, o que a volta desfaz) são do servidor: aqui só se mostra e pede.
const DIAS_SEMANA = ["domingo", "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado"];

// "quarta-feira, 23/12/2026 às 10:30"
function diaEHora(iso) {
  if (!iso) return "—";
  const [a, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${DIAS_SEMANA[new Date(a, m - 1, d).getDay()]}, ${fmt.dataHora(iso)}`;
}

// "na quarta-feira, 23/12/2026 às 10:30"; "no sábado, …"
function noDia(iso) {
  const t = diaEHora(iso);
  return `${/^(sábado|domingo)/.test(t) ? "no" : "na"} ${t}`;
}

// "quarta-feira, 23/12/2026" (sem a hora)
function soODia(iso) {
  const [a, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${DIAS_SEMANA[new Date(a, m - 1, d).getDay()]}, ${fmt.data(iso.slice(0, 10))}`;
}

// A volta de uma liberação feita agora: o dia que o servidor calculou (dois dias úteis depois, pelo estado do cliente), na hora
// deste instante. O servidor refaz a conta ao receber o pedido.
function voltaSeLiberarAgora(l) {
  const agora = new Date(), dois = (n) => String(n).padStart(2, "0");
  return `${l.volta_prevista.slice(0, 10)}T${dois(agora.getHours())}:${dois(agora.getMinutes())}`;
}

function novaChave() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

// "limite R$ 6.000,00 (o normal é R$ 5.000,00) · prazo 07 DIAS (o normal é 28 DIAS)"
function oQueLiberou(x) {
  const partes = [];
  if (x.limite_temporario != null) partes.push(`limite <b>${fmt.moeda2(x.limite_temporario)}</b> (o normal é ${fmt.moeda2(x.limite_normal)})`);
  if (x.prazo_temporario) partes.push(`prazo <b>${esc(x.prazo_temporario)}</b> (o normal é ${esc(x.prazo_normal)})`);
  return partes.join(" · ");
}

// A liberação em aberto do cliente, no lugar da comparação com a decisão mais recente (que volta a aparecer quando o
// cadastro volta ao normal).
function blocoLiberacao(r) {
  const l = r.liberacoes, x = l.ativa, o = oQueLiberou(x);
  const quem = `Liberada por ${esc(x.feita_por)} em ${fmt.dataHora(x.feita_em)}`;
  const just = `<small class="cr-lib-just">${esc(x.justificativa)}</small>`;
  if (x.situacao === "gravando") {
    return `<div class="cr-erp cr-erp-gravando cr-erp-acao" role="status">${icone("relogio")}<span><b>Liberação temporária:</b> gravando no ERP
      ${o}, a pedido de ${esc(x.feita_por)}. O coletor grava em até 20 segundos.</span>${just}</div>`;
  }
  if (x.situacao === "voltando") {
    return `<div class="cr-erp cr-erp-gravando cr-erp-acao" role="status">${icone("relogio")}<span><b>Liberação temporária:</b> voltando o
      cadastro do ERP ao normal (estava com ${o}). O coletor grava em até 20 segundos.</span>${just}</div>`;
  }
  if (x.situacao === "problema") {
    return `<div class="cr-erp ruim cr-erp-acao">${icone("alerta")}<span><b>Liberação temporária que não voltou ao normal.</b> O cadastro do
      ERP pode ainda estar com ${o}. ${quem}; devia ter voltado ${noDia(x.volta_em)}. O que aconteceu:
      ${esc(x.desfecho || "o painel não conseguiu gravar a volta")}. Confira o limite e o prazo do cliente no ERP.</span>
      ${l.pode ? `<span class="cr-lib-botoes"><button type="button" class="btn primario" data-lib-resolver="tentar">${icone("restaurar")}Tentar voltar de novo</button>
        <button type="button" class="btn" data-lib-resolver="encerrar">${icone("certo")}Já acertei no ERP</button></span>` : ""}${just}</div>`;
  }
  const botao = l.pode ? `<button type="button" class="btn cr-erp-gravar" data-lib-voltar>${icone("restaurar")}Voltar ao normal agora</button>` : "";
  if (x.atrasada) {
    return `<div class="cr-erp ruim cr-erp-acao">${icone("alerta")}<span><b>Liberação temporária que ainda não voltou ao normal:</b> ${o}.
      ${quem}. Devia ter voltado ${noDia(x.volta_em)}${x.motivo_do_atraso ? `, mas ${esc(x.motivo_do_atraso)}` : ""}.
      O painel volta o cadastro assim que o coletor conseguir gravar.</span>${botao}${just}</div>`;
  }
  return `<div class="cr-erp cr-lib-vigor cr-erp-acao">${icone("ampulheta")}<span><b>Liberação temporária em vigor:</b> ${o}. ${quem}.
    Volta ao normal sozinha <b>${noDia(x.volta_em)}</b>.</span>${botao}${just}</div>`;
}

// Uma liberação que já acabou, na lista com as reanálises e as capas.
function itemLiberacao(x) {
  const voltou = x.situacao === "encerrada" && (x.voltou_limite || x.voltou_prazo) && x.voltou_limite !== false && x.voltou_prazo !== false;
  const chip = x.situacao === "nao_gravada" ? `<span class="status ruim">${icone("x")}não foi gravada no ERP</span>`
    : voltou ? `<span class="status bom">${icone("certo")}voltou ao normal</span>`
    : x.encerrada_por && /^dada por resolvida/.test(x.desfecho || "") ? `<span class="status neutro">${icone("certo")}resolvida no ERP</span>`
    : `<span class="status neutro">${icone("ampulheta")}encerrada</span>`;
  const valores = [x.limite_temporario != null && `<span>Limite ${fmt.moeda2(x.limite_normal)} → <b>${fmt.moeda2(x.limite_temporario)}</b></span>`,
    x.prazo_temporario && `<span>prazo ${esc(x.prazo_normal)} → <b>${esc(x.prazo_temporario)}</b></span>`].filter(Boolean).join("");
  const fim = x.desfecho ? `${esc(maiuscula(x.desfecho))}${x.encerrada_em ? ` (${fmt.dataHora(x.encerrada_em)}${x.encerrada_por ? `, por ${esc(x.encerrada_por)}` : ""})` : ""}.` : "";
  return `
  <li class="cr-hist-item">
    <div class="cr-hist-cab">
      <span class="cr-hist-quando"><b>${fmt.dataHora(x.feita_em)}</b> · ${esc(x.feita_por)}</span>
      <span class="cr-hist-tipo">Liberação temporária</span>
      ${chip}
    </div>
    <p class="cr-hist-valores">${valores}<small>${fim}</small></p>
    <p class="cr-hist-just">${esc(x.justificativa)}</p>
  </li>`;
}

// Por que a liberação temporária não pode ser pedida agora (null = pode): o botão fica desligado, com o motivo embaixo.
function motivoSemTemporaria() {
  const r = estado.reanalises, g = r?.gravacao, l = r?.liberacoes;
  if (!g || !l?.pode) return null;
  if (l.ativa) return "este cliente já está com uma liberação temporária em aberto; para liberar outra, primeiro mande a atual voltar ao normal, em “Reanálises deste cliente”";
  if (g.indisponivel) return g.indisponivel;
  if (!g.erp.id_prazo) return "este cliente está sem prazo no cadastro do ERP; defina o prazo dele por uma reanálise antes";
  return null;
}

// Os três botões de liberar temporariamente do formulário de registro. qual: "limite", "prazo" ou "os_dois" (o que fica
// temporário). O limite, o prazo e a justificativa são os do formulário. Em "limite" e "prazo", o outro campo, se
// estiver diferente do cadastro, fica de vez: o servidor o registra como reanálise e manda tudo ao ERP numa gravação só.
const TEMPORARIA = { temp_limite: "limite", temp_prazo: "prazo", temp_ambos: "os_dois" };

async function liberarTemporaria(f, qual) {
  const a = estado.parecer, r = estado.reanalises, erp = r?.gravacao?.erp, l = r?.liberacoes;
  if (!a || !erp || !l?.pode) return;
  const limite = lerValor(f.liberado.value, true), prazo = f.prazo.value, justificativa = f.justificativa.value.trim();
  const mudaLimite = limite != null && Math.abs(limite - erp.limite) >= 0.005, mudaPrazo = !!prazo && nomePrazo(prazo) !== nomePrazo(erp.prazo);
  const faltou = limite == null ? [f.liberado, "Digite o limite, em reais."]
    : !prazo ? [f.prazo, "Escolha o prazo."]
    : qual === "limite" && !mudaLimite ? [f.liberado, "O limite é o mesmo do cadastro do ERP: não há limite para liberar temporariamente."]
    : qual === "prazo" && !mudaPrazo ? [f.prazo, "O prazo é o mesmo do cadastro do ERP: não há prazo para liberar temporariamente."]
    : !mudaLimite && !mudaPrazo ? [f.liberado, "O limite e o prazo são os mesmos do cadastro do ERP: mude o que vai ser liberado temporariamente."]
    : justificativa.length < 10 ? [f.justificativa, "Escreva a justificativa (pelo menos 10 letras): para qual venda é a liberação."] : null;
  if (faltou) {
    toast(faltou[1], "erro");
    faltou[0].focus();
    return;
  }
  const tempLimite = mudaLimite && qual !== "prazo", tempPrazo = mudaPrazo && qual !== "limite";
  const deVezLimite = mudaLimite && !tempLimite, deVezPrazo = mudaPrazo && !tempPrazo;
  const titulo = { limite: "Liberar apenas o limite temporariamente", prazo: "Liberar apenas o prazo temporariamente",
    os_dois: "Liberar o limite e o prazo temporariamente" }[qual];
  const hoje = `${fmt.moeda2(erp.limite)} · ${erp.prazo || "sem prazo"}`;
  const fica = `${fmt.moeda2(mudaLimite ? limite : erp.limite)} · ${mudaPrazo ? prazo : erp.prazo}`;
  const depois = `${fmt.moeda2(deVezLimite ? limite : erp.limite)} · ${deVezPrazo ? prazo : erp.prazo}`;
  const temporario = [tempLimite && `o limite de ${fmt.moeda2(limite)}`, tempPrazo && `o prazo ${prazo}`].filter(Boolean).join(" e ");
  const deVez = deVezLimite ? `De vez: o limite de ${fmt.moeda2(limite)} (fica registrado como reanálise)\n`
    : deVezPrazo ? `De vez: o prazo ${prazo} (fica registrado como reanálise)\n` : "";
  if (!confirm(`${titulo} e gravar no cadastro do ERP?\n\n${r.cadastro.nome} (código ${r.cliente})\n\nHoje no ERP: ${hoje}\nFica agora: ${fica}\n\nTemporário: ${temporario}\n${deVez}Depois da volta, ${noDia(voltaSeLiberarAgora(l))}: ${depois}\n\nVale na hora para os próximos pedidos do cliente.`)) return;
  f.querySelectorAll('button[type="submit"]').forEach((b) => { b.disabled = true; });
  estado.chaveTemporaria ||= novaChave(); // o mesmo envio repetido (clique duplo, a rede repetiu) não libera duas vezes
  try {
    const novo = await api("/api/credito/liberacao", { json: { chave: estado.chaveTemporaria, cliente: r.cliente, limite, prazo,
      justificativa, limite_visto: erp.limite, prazo_visto: erp.prazo, temporario: qual,
      // para a parte que fica de vez, registrada como reanálise:
      pedido: a.pedido, dados_ate: estado.dados?.extraido_em, passar_bloqueio: !!f.passar?.checked } });
    estado.chaveTemporaria = null;
    estado.rascunho = null;
    if (estado.reanalises !== r) return;
    estado.reanalises = { ...novo, cliente: r.cliente, chave: r.chave };
    desenharHistorico();
    desenharRegistro();
    toast(`${novo.reanalise ? "Reanálise registrada e liberação temporária feita" : "Liberação temporária registrada"}. Pedido de gravação enviado ao coletor: ele grava em até 20 segundos.`);
  } catch (e) {
    toast(e.message, "erro");
    if (e.status === 400) estado.chaveTemporaria = null; // recusada: o próximo envio é outro
    if (e.status === 400 && /atualizados/.test(e.message)) carregar(true); // extração nova: refaz a página e o parecer
    else if (estado.reanalises === r && /mudaram|em andamento|em aberto|prazo mínimo|foi registrada/.test(e.message)) carregarReanalises(); // mostra como está agora
  } finally {
    resumoRegistro(); // religa os botões
  }
}

// "Voltar ao normal agora", "Tentar voltar de novo" e "Já acertei no ERP".
async function mudarLiberacao(botao, rota, corpo, pergunta, feito) {
  const r = estado.reanalises, x = r?.liberacoes?.ativa;
  if (!x || (pergunta && !confirm(pergunta(r, x)))) return;
  botao.disabled = true;
  try {
    const novo = await api(rota, { json: { id: x.id, ...corpo } });
    if (estado.reanalises !== r) return;
    estado.reanalises = { ...novo, cliente: r.cliente, chave: r.chave };
    desenharHistorico();
    toast(feito(novo.liberacoes?.ativa));
  } catch (e) {
    toast(e.message, "erro");
    if (estado.reanalises === r) carregarReanalises();
  }
}

const voltarLiberacao = (botao) => mudarLiberacao(botao, "/api/credito/liberacao/voltar", {},
  (r, x) => {
    const partes = [x.limite_temporario != null && `Limite: ${fmt.moeda2(x.limite_temporario)} → ${fmt.moeda2(x.limite_normal)}`,
      x.prazo_temporario && `Prazo: ${x.prazo_temporario} → ${x.prazo_normal}`].filter(Boolean);
    return `Voltar o cadastro do ERP ao normal agora?\n\n${r.cadastro.nome} (código ${r.cliente})\n\n${partes.join("\n")}\n\nO que tiver sido mudado no ERP depois da liberação fica como está.`;
  },
  (a) => (a?.situacao === "voltando" ? "Pedido enviado ao coletor. Ele grava a volta em até 20 segundos."
    : "O coletor não pode gravar agora: a volta será feita assim que ele puder."));

const resolverLiberacao = (botao) => mudarLiberacao(botao, "/api/credito/liberacao/resolver", { como: botao.dataset.libResolver },
  botao.dataset.libResolver === "encerrar"
    ? () => "Dar esta liberação por resolvida?\n\nUse só depois de conferir, no ERP, que o limite e o prazo do cliente estão certos. O painel não vai mais tentar voltar o cadastro."
    : null,
  (a) => (!a ? "Liberação temporária dada por resolvida."
    : a.situacao === "voltando" ? "Pedido enviado ao coletor. Ele grava a volta em até 20 segundos."
    : "O coletor não pode gravar agora: a volta será feita assim que ele puder."));

// O aviso de quando a liberação muda de situação enquanto a página espera (antes: a que estava em aberto).
function avisarLiberacao(antes, novo) {
  const l = novo.liberacoes;
  if (!antes || !l) return false;
  const d = l.ativa?.id === antes.id ? l.ativa : (l.historico || []).find((x) => x.id === antes.id);
  if (!d || d.situacao === antes.situacao) return false;
  if (antes.situacao === "gravando" && d.situacao === "em_vigor") toast(`Liberação temporária gravada no ERP. Volta ao normal ${noDia(d.volta_em)}.`);
  else if (d.situacao === "nao_gravada") toast(`Liberação temporária NÃO gravada: ${(d.desfecho || "").replace(/^não foi gravada no ERP: /, "") || "o coletor não atendeu"}.`, "erro");
  else if (d.situacao === "encerrada") toast(`Liberação temporária encerrada: ${d.desfecho || "o cadastro voltou ao normal"}.`);
  else if (d.situacao === "problema") toast("A liberação temporária não conseguiu voltar ao normal. Veja o motivo e confira o cadastro no ERP.", "erro");
  else if (antes.situacao === "voltando" && d.situacao === "em_vigor") toast("Não deu para voltar ao normal agora. O painel tenta de novo sozinho.", "erro");
  return true;
}

function desenharRegistro() {
  const alvo = document.getElementById("cr-registro"), a = estado.parecer, r = estado.reanalises;
  if (!alvo || !a || !r || r.cliente !== a.cliente.id) return;
  if (r.erro) { alvo.innerHTML = ""; return; } // o cartão das reanálises já mostra o erro
  if (!r.ativo) { alvo.innerHTML = `<div class="aviso">${icone("info")}<span>${esc(r.aviso)}</span></div>`; return; }
  const s = estado.rascunho?.cliente === a.cliente.id ? estado.rascunho : null;
  const liberado = s?.digitou ? s.liberado : fmt.num(a.pedido, 2);
  // o prazo "de hoje" é o do cadastro que o painel conhece: o da leitura ou, se for mais novo, o que o coletor respondeu
  const prazoHoje = nomePrazo(r.gravacao?.erp ? r.gravacao.erp.prazo : a.cliente.prazo);
  const prazo = s ? s.prazo : (r.prazos.find((x) => nomePrazo(x) === prazoHoje) || "");
  const opcoes = r.prazos.map((x) => `<option value="${esc(x)}"${x === prazo ? " selected" : ""}>${esc(x)}${nomePrazo(x) === prazoHoje ? " (de hoje)" : ""}</option>`).join("");
  alvo.innerHTML = `
    <form class="cr-registro-form" id="cr-registro-form" novalidate>
      <div class="cr-registro-cab"><h4>${icone("caderneta")}Registrar reanálise</h4>
        <p>Grava a decisão com os números do cliente de agora (dados até ${fmt.dataHora(r.dados_ate)}). ${r.gravacao?.pode
          ? "“Registrar reanálise e gravar no ERP” registra a decisão e já põe o limite e o prazo liberados no cadastro do ERP."
          : "O painel não muda o ERP: depois de registrar, mude o limite e o prazo lá."}${r.liberacoes?.pode
          ? ` Os três botões de <b>liberar temporariamente</b> são para uma venda só: o que for temporário vai para o ERP agora e volta sozinho ao de hoje dois dias úteis depois (${soODia(r.liberacoes.volta_prevista)}), na mesma hora. Em “apenas limite” e “apenas prazo”, o outro campo, se estiver diferente do cadastro, fica de vez e é registrado como reanálise.`
          : ""}</p></div>
      <div class="cr-registro-campos">
        <label class="campo-form"><span>Limite liberado (R$)</span>
          <input type="text" name="liberado" inputmode="decimal" autocomplete="off" spellcheck="false" value="${esc(liberado)}"></label>
        <label class="campo-form"><span>Prazo liberado</span><span class="campo"><span class="ic-campo">${icone("calendario")}</span>
          <select name="prazo">${prazo && r.prazos.includes(prazo) ? "" : `<option value="" selected>Escolha o prazo</option>`}${opcoes}</select></span></label>
      </div>
      <label class="campo-form"><span>Justificativa</span>
        <textarea name="justificativa" rows="3" maxlength="2000" placeholder="Por que liberou esse limite e esse prazo?">${esc(s?.justificativa || "")}</textarea>
        <small>Não escreva CPF, telefone ou endereço: o Assistente lê as justificativas.</small></label>
      <p class="cr-registro-resumo" id="cr-registro-resumo" aria-live="polite"></p>
      <div id="cr-registro-bloqueio" aria-live="polite"></div>
      <div class="cr-registro-botoes">
        ${r.gravacao?.pode
          // quem pode gravar no ERP registra e grava num botão só (não há o que só registra); quem não pode, só registra
          // (todos os botões do formulário na cor neutra, a pedido: nenhum em laranja)
          ? `<button class="btn" type="submit" name="acao" value="gravar"${r.gravacao.indisponivel ? ' data-indisponivel="1"' : ""}>${icone("disco")}Registrar reanálise e gravar no ERP</button>`
          : `<button class="btn" type="submit" name="acao" value="registrar">${icone("certo")}Registrar reanálise</button>`}
        ${r.gravacao?.pode && r.gravacao.indisponivel ? `<small class="cr-registro-aviso">Não dá para gravar no ERP agora: ${esc(r.gravacao.indisponivel)}.</small>` : ""}
        ${r.liberacoes?.pode ? `
        <div class="cr-registro-temp" role="group" aria-label="Liberar temporariamente, só para uma venda">
          <button class="btn" type="submit" name="acao" value="temp_limite" title="Só o limite é temporário e volta ao de hoje dois dias úteis depois; o prazo do formulário, se for diferente do cadastro, fica de vez">${icone("ampulheta")}Liberar apenas limite temporariamente</button>
          <button class="btn" type="submit" name="acao" value="temp_prazo" title="Só o prazo é temporário e volta ao de hoje dois dias úteis depois; o limite do formulário, se for diferente do cadastro, fica de vez">${icone("ampulheta")}Liberar apenas prazo temporariamente</button>
          <button class="btn" type="submit" name="acao" value="temp_ambos" title="O limite e o prazo do formulário são temporários: os dois voltam ao de hoje dois dias úteis depois">${icone("ampulheta")}Liberar limite e prazo temporariamente</button>
        </div>
        <small class="cr-registro-aviso" id="cr-temp-aviso" hidden></small>` : ""}
      </div>
    </form>`;
  resumoRegistro();
}

// ---------- prazo mínimo entre reanálises (a regra é do servidor: Reanalises._bloqueio) ----------
const desdeBloqueio = (b) => (b.origem === "capa" ? "a capa de análise de crédito" : "a reanálise");
const textoBloqueio = (b) => `aumento só a partir de ${fmt.data(b.aumento_a_partir_de)} (prazo mínimo de ${b.dias} dias desde ${desdeBloqueio(b)} de ${fmt.data(b.ultima_em)})`;

function avisoBloqueio(b) {
  if (!b) return "";
  return `<p class="cr-bloqueio">${icone("cadeado")}<span><b>Próximo aumento de limite a partir de ${fmt.data(b.aumento_a_partir_de)}</b>:
    prazo mínimo de ${b.dias} dias desde ${desdeBloqueio(b)} de ${fmt.data(b.ultima_em)}. Redução, corte e manter o limite podem ser registrados.</span></p>`;
}

// Só aumento esbarra no prazo: quem não é administrador não registra; o administrador marca "Registrar mesmo assim".
function bloqueioRegistro(f, aumento) {
  const b = estado.reanalises?.bloqueio, alvo = f.querySelector("#cr-registro-bloqueio");
  const bloqueado = !!(b && aumento);
  if (!bloqueado) alvo.innerHTML = "";
  else if (!alvo.firstChild) {
    alvo.innerHTML = `
      <div class="cr-bloqueio">${icone("cadeado")}<span>Este cliente está no prazo mínimo entre reanálises: <b>${textoBloqueio(b)}</b>.
        ${ctx.admin ? "Como administrador, você pode registrar mesmo assim, e a reanálise fica marcada como “passou do bloqueio”."
          : "Redução, corte ou manter o limite podem ser registrados."}${estado.reanalises?.liberacoes?.pode
          ? " Liberar o limite temporariamente (só ele, ou com o prazo) não entra nesse prazo." : ""}</span></div>
      ${ctx.admin ? `<label class="cr-passar"><input type="checkbox" name="passar">Registrar mesmo assim</label>` : ""}`;
  }
  const parado = bloqueado && !(ctx.admin && f.passar?.checked);
  // o de gravar no ERP também fica desligado enquanto nenhuma gravação pode ser pedida (o aviso embaixo diz por quê); os
  // de liberar temporariamente têm os motivos deles, e o prazo mínimo só desliga o "apenas prazo", em que o aumento
  // do limite ficaria de vez
  const semTemporaria = motivoSemTemporaria(), aviso = f.querySelector("#cr-temp-aviso");
  f.querySelectorAll('button[type="submit"]').forEach((b) => {
    b.disabled = TEMPORARIA[b.value] ? semTemporaria != null || (b.value === "temp_prazo" && parado)
      : parado || b.dataset.indisponivel === "1";
  });
  if (aviso) {
    const mostrar = semTemporaria && semTemporaria !== estado.reanalises?.gravacao?.indisponivel; // esse já está no aviso de cima
    aviso.hidden = !mostrar;
    aviso.textContent = mostrar ? `Não dá para fazer a liberação temporária agora: ${semTemporaria}.` : "";
  }
}

// O que o registro vai gravar, enquanto a pessoa digita.
function resumoRegistro() {
  const f = document.getElementById("cr-registro-form"), a = estado.parecer;
  if (!f || !a) return;
  const v = lerValor(f.liberado.value, true), prazo = f.prazo.value;
  // contra o cadastro que o painel conhece (a leitura, ou o que o coletor respondeu depois dela)
  const erp = estado.reanalises?.gravacao?.erp;
  const antes = erp ? erp.limite : a.numeros.limite_atual, prazoAntes = erp ? erp.prazo : a.cliente.prazo;
  let limite;
  if (v == null) limite = "Digite o limite liberado (0 corta o crédito)";
  else if (Math.abs(v - antes) < 0.005) limite = `Mantém o limite de ${fmt.moeda2(antes)}`;
  else {
    const varia = antes > 0 ? ` (${v > antes ? "+" : "−"}${fmt.pct(Math.abs(v / antes - 1), 0)})` : "";
    limite = `Limite ${fmt.moeda2(antes)} → <b>${fmt.moeda2(v)}</b>${varia}`;
  }
  const partes = [limite];
  if (prazo) partes.push(nomePrazo(prazo) === nomePrazo(prazoAntes) ? `mantém o prazo ${esc(prazo)}` : `prazo ${esc(prazoAntes || "não informado")} → <b>${esc(prazo)}</b>`);
  const outro = v != null && Math.abs(v - a.pedido) >= 0.005
    ? `<small>O parecer acima é do limite pedido (${fmt.moeda2(a.pedido)}); o registro guarda também o da regra para o valor liberado.</small>` : "";
  f.querySelector("#cr-registro-resumo").innerHTML = partes.join(" · ") + outro;
  bloqueioRegistro(f, v != null && v > antes + 0.005);
}

// gravar: o botão "Registrar reanálise e gravar no ERP". O servidor registra e pede a gravação num pedido só; se a
// gravação não puder ser pedida, a reanálise fica registrada e a resposta diz o motivo.
async function registrar(f, gravar = false) {
  const a = estado.parecer, r = estado.reanalises;
  if (!a || !r?.ativo) return;
  const liberado = lerValor(f.liberado.value, true), justificativa = f.justificativa.value.trim();
  const faltou = liberado == null ? [f.liberado, "Digite o limite liberado, em reais (0 corta o crédito)."]
    : !f.prazo.value ? [f.prazo, "Escolha o prazo liberado."]
    : justificativa.length < 10 ? [f.justificativa, "Escreva a justificativa (pelo menos 10 letras)."] : null;
  if (faltou) {
    toast(faltou[1], "erro");
    faltou[0].focus();
    return;
  }
  const erp = r.gravacao?.erp;
  let extra = {};
  if (gravar && erp) {
    const antes = `${fmt.moeda2(erp.limite)} · ${erp.prazo || "sem prazo"}`, depois = `${fmt.moeda2(liberado)} · ${f.prazo.value}`;
    const igual = Math.abs(erp.limite - liberado) < 0.005 && (erp.prazo || "").split(/\s+/).join(" ").trim() === f.prazo.value.split(/\s+/).join(" ").trim();
    // com o cadastro já assim não há o que confirmar: o servidor registra e responde que não havia o que gravar
    // com uma liberação temporária em vigor, a decisão definitiva fica no lugar dela, e nada volta sozinho depois
    const temporaria = r.liberacoes?.ativa
      ? "\n\nEste cliente está com uma liberação temporária em aberto. Gravada esta reanálise, a liberação é encerrada: o cadastro fica com o que for gravado agora e não volta sozinho ao valor de antes."
      : "";
    if ((!igual || temporaria) && !confirm(`Registrar a reanálise e gravar no cadastro do ERP?\n\n${r.cadastro.nome} (código ${r.cliente})\n\nHoje no ERP: ${antes}\nVai ficar: ${depois}${temporaria}\n\nVale na hora para os próximos pedidos do cliente.`)) return;
    extra = { gravar: true, limite_visto: erp.limite, prazo_visto: erp.prazo };
  }
  f.querySelectorAll('button[type="submit"]').forEach((b) => { b.disabled = true; });
  try {
    const novo = await api("/api/credito/reanalise", { json: { chave: r.chave, cliente: a.cliente.id, pedido: a.pedido,
      liberado, prazo: f.prazo.value, justificativa, dados_ate: estado.dados?.extraido_em, passar_bloqueio: !!f.passar?.checked,
      ...extra } });
    estado.rascunho = null;
    estado.reanalises = { ...novo, cliente: a.cliente.id };
    desenharHistorico();
    desenharRegistro();
    const g = novo.gravar;
    if (g?.pedido) toast("Reanálise registrada. Pedido de gravação enviado ao coletor: ele grava em até 20 segundos.");
    else if (g?.igual) toast("Reanálise registrada. O cadastro do ERP já está com esse limite e esse prazo: não havia o que gravar.");
    else if (g?.ja_pedido) toast("Esta reanálise já estava registrada, e a gravação no ERP já tinha sido pedida.");
    else if (g?.motivo) toast(`Reanálise registrada, mas NÃO gravada no ERP: ${g.motivo.replace(/^Não deu para pedir a gravação: /, "").replace(/\.$/, "")}.`, "erro");
    else toast(novo.ja_existia ? "Esta reanálise já estava registrada."
      : novo.gravacao?.pode ? "Reanálise registrada. Para pôr no ERP, use o botão “Gravar no ERP”, em “Reanálises deste cliente”."
      : "Reanálise registrada. Agora mude o limite e o prazo no ERP.");
  } catch (e) {
    toast(e.message, "erro");
    if (e.status === 400 && /atualizados/.test(e.message)) carregar(true); // extração nova: refaz a página e o parecer
    else if (e.status === 400 && /prazo mínimo/.test(e.message)) carregarReanalises(); // outro registrou antes: o bloqueio aparece
  } finally {
    resumoRegistro(); // religa os botões (o formulário pode ter sido refeito); desligados se o aumento continua bloqueado
  }
}

async function excluirReanalise(id, botao) {
  if (!confirm("Excluir esta reanálise? Ela sai desta página e do Assistente.")) return;
  const cliente = estado.reanalises?.cliente;
  botao.disabled = true;
  try {
    const r = await api("/api/credito/reanalise/excluir", { json: { id } });
    estado.reanalises = { ...r, cliente };
    desenharHistorico();
    desenharRegistro();
    toast("Reanálise excluída.");
  } catch (e) {
    toast(e.message, "erro");
    botao.disabled = false;
  }
}

function comoParecer(r) {
  if (!r) return "";
  const pct = (v) => fmt.pct(v, 0);
  return `
          <li><b>Parecer de um limite novo</b> (com um cliente escolhido): o limite total que o cliente vai ter, contra
            o histórico inteiro dele (qualquer vendedor, sem os filtros de mês, ano e vendedor) nos últimos 12 meses até o
            dia da extração. É uma regra fixa, sem IA, que conta por título, pelo vencimento da última parcela (a tabela
            e os cartões contam por parcela). <b>Não indicado</b>: título em aberto vencido há mais de
            ${r.tolerancia} dias, pontualidade abaixo de ${pct(r.pontual_min)} ou limite pedido acima de ${r.folga_max}× o
            maior saldo em aberto. <b>Indicado com ressalvas</b>: vencido há até ${r.tolerancia} dias; pontualidade abaixo
            de ${pct(r.pontual_ok)} ou menos de ${r.min_quitados} títulos quitados; cliente há menos de ${r.meses_cliente}
            meses; limite pedido acima do que o histórico sustenta (${r.folga_ok}× o maior saldo em aberto, arredondado
            para cima em ${fmt.moeda(r.arredondar)}); já deve mais que o limite pedido; ou
            nenhuma compra há mais de ${r.dias_sem_compra} dias. Senão, <b>Indicado</b>. Um limite igual ou menor que o de
            hoje não conta como aumento. <b>Maior saldo em aberto</b>: o máximo que o cliente deveu ao mesmo tempo nos 12
            meses, pelo valor dos títulos (sem descontar as parcelas já pagas). <b>Limite
            sugerido</b>: o que o histórico sustenta (${r.folga_ok}× esse saldo, arredondado); não aparece
            com inadimplência nem com pontualidade abaixo de ${pct(r.pontual_min)}.</li>`;
}

function comoCalcula(d, i) {
  return `
  <section class="cartao secao entra metodo" style="--i:${i}">
    <details>
      <summary>
        <h3>${icone("info")}Como os números são calculados</h3>
        <span class="sub">As mesmas regras da página do Power BI, com as correções combinadas</span>
      </summary>
      <div class="metodo-corpo">
        <ol class="metodo-passos">
          <li><b>Base:</b> os títulos a receber do ERP de venda a cliente (origem VENDA, tipo CLIENTE) que não foram
            cancelados, desde o primeiro. Mês e ano filtram pela <b>data de emissão</b>; mês sem ano vale para aquele mês em
            todos os anos. O vendedor é o <b>vendedor do título</b>, não o da carteira do cliente.</li>
          <li><b>Compras:</b> valor total e quantidade de títulos; ticket médio = valor ÷ quantidade.</li>
          ${d.por_parcela === false
            ? `<li><b>Por título, por enquanto:</b> as parcelas uma a uma ainda não chegaram do computador da empresa. Até
              lá, o atraso, a pontualidade e a inadimplência contam por título, pelo vencimento da última parcela.</li>`
            : `<li><b>Parcela a parcela:</b> nos boletos divididos (7, 14, 21 dias…), cada parcela conta pelo próprio
              vencimento, como na página Inadimplência. Num boleto de 3 parcelas com a 1ª vencida há 8 dias e a última
              ainda a vencer, a 1ª já é inadimplente: não espera a última vencer.</li>`}
          <li><b>Pontualidade:</b> ${d.por_parcela === false ? "títulos quitados" : "parcelas quitadas"} até 7 dias depois do
            vencimento ÷ ${d.por_parcela === false ? "títulos quitados" : "parcelas quitadas"}. No Power BI o cartão mostrava
            só 0 ou 1 (e contava o título inteiro); aqui sai em %.</li>
          <li><b>Inadimplência:</b> o que falta pagar ${d.por_parcela === false ? "dos títulos em aberto vencidos" : "das parcelas em aberto vencidas"}
            há mais de 7 dias (a mesma conta da página Inadimplência). O parecer de um limite novo continua por título:
            lá, o boleto só conta quando a última parcela passa dos 7 dias, e pelo valor cheio.</li>
          <li><b>Valor já pago:</b> na parcela quitada, o valor dela; na parcela paga em parte, o que entrou nela. O do
            boleto é a soma das parcelas. Juros e abatimento não contam.</li>
          <li><b>Limite já utilizado:</b> tudo o que o cliente ainda tem em aberto: <b>todos</b> os títulos em aberto dele,
            de qualquer emissão e vendedor, menos as parcelas já pagas. Não depende do mês, do ano nem do vendedor.</li>
          <li><b>Limite restante:</b> limite do cadastro − limite já utilizado (no Power BI, com mês e ano escolhidos, só os
            emitidos no período entravam, e as parcelas pagas não voltavam). Negativo = passou do limite. Com vários clientes
            escolhidos, os limites e o que está em aberto somam. Limite, utilizado, prazo e restante só aparecem com cliente
            escolhido.</li>
          <li><b>Bloqueio no ERP:</b> se o cliente está bloqueado hoje no cadastro do ERP, desde quando e a observação
            escrita lá. Quem foi desbloqueado costuma ficar com a observação do bloqueio antigo, que aparece em cinza. O
            ERP não guarda o histórico, só como o cliente está agora. O bloqueio não muda o parecer: ele aparece ao lado.</li>
          ${comoParecer(d.regra_parecer)}
          <li><b>Reanálise</b> (com um cliente escolhido, depois do parecer): quem tem a página registra o limite e o
            prazo liberados e a justificativa, e o painel guarda junto os números do cliente naquele momento (compras,
            pontualidade, o que está em aberto, os 12 meses da regra, o mês a mês, o bloqueio no ERP e o parecer), para
            comparar decisões depois e para o Assistente. O registro fica só no site; quem pode gravar no ERP registra e
            grava no mesmo botão, e os outros registram e mudam o limite e o prazo no ERP. Não dá para editar: quem registrou ou
            um administrador exclui e registra de novo.</li>
          <li><b>Gravar no ERP:</b> quem o administrador marcou em Configurar vê, ao registrar, o botão “Registrar
            reanálise e gravar no ERP”, que registra e já manda o limite e o prazo liberados para o cadastro do ERP. Em
            “Reanálises deste cliente”, a página compara a decisão mais recente (a reanálise ou a capa de análise) com o
            cadastro do ERP e, quando são diferentes, mostra o botão “Gravar no ERP” (para a capa, para o que foi
            registrado por quem não pode gravar e para pedir de novo). Nos dois, o painel manda o limite e o prazo ao coletor, que relê
            o cadastro, só grava se ele ainda está como a página mostrava e confirma em até 20 segundos. Se alguém mudou o cadastro no
            ERP nesse meio tempo, nada é gravado e a página mostra como ele está. O painel muda só o limite e o prazo;
            bloqueio, vendedor e o resto do cadastro continuam sendo mudados no ERP. Fica registrado quem pediu cada
            gravação, com o antes e o depois.</li>
          <li><b>Liberação temporária</b> (com um cliente escolhido, nos três botões de liberar temporariamente, junto de
            “Registrar reanálise e gravar no ERP”): para liberar um limite ou um prazo só para uma venda. Quem pode
            gravar no ERP põe o limite e o prazo no formulário, escreve para qual venda é e escolhe o que é temporário:
            <b>apenas limite</b>, <b>apenas prazo</b> ou <b>limite e prazo</b>. Em “apenas limite” e “apenas prazo”, o
            outro campo, se estiver diferente do cadastro, fica de vez e é registrado como reanálise (com 5.000 e 28
            DIAS no cadastro e 8.000 e 07 DIAS no formulário, “apenas prazo” deixa o limite em 8.000 de vez e o prazo
            em 07 DIAS só até a volta). Tudo vai ao ERP numa gravação só; o painel grava o valor temporário no cadastro do ERP e, <b>dois dias úteis
            depois, na mesma hora</b>, devolve sozinho o valor que estava antes (liberada na terça às 10h, volta na
            quinta às 10h; na sexta às 16h, volta na terça às 16h; feriado e fim de semana não contam, pelo calendário do estado do cliente). A volta só
            desfaz o que ainda está com o valor temporário: se alguém mudou o limite ou o prazo no ERP nesse meio
            tempo, o que a pessoa mudou fica. Dá para voltar antes, no botão “Voltar ao normal agora”. A parte
            temporária não é reanálise e não conta no prazo mínimo entre reanálises. Uma por cliente de cada
            vez; uma reanálise gravada no ERP por cima encerra a liberação, e nada volta sozinho (se essa gravação
            não for feita, a liberação continua e volta na hora). A que não conseguiu voltar fica marcada em vermelho na
            página do cliente até alguém resolver.</li>
          <li><b>Prazo mínimo entre reanálises:</b> ${d.regras ? (d.regras.intervalo_reanalise_dias
              ? `${d.regras.intervalo_reanalise_dias} dias` : "desligado (0 dias)") : "o que o administrador definir"},
            em Configurar (administrador). Depois de uma reanálise do cliente, um <b>aumento</b> de limite só pode ser
            registrado passado esse prazo, contado do dia dela; redução, corte e manter o limite passam sempre, e uma
            reanálise excluída não conta. O administrador pode registrar mesmo assim, e a reanálise fica marcada como
            “passou do bloqueio”.</li>
          <li><b>Dados do Serasa</b> (com um cliente escolhido): quem tem a página envia o PDF do Relato – Pessoa
            Jurídica, e o painel lê e guarda só a data de fundação, o score (com a probabilidade de inadimplência e o
            risco), os títulos por faixa de atraso, a pontualidade em R$ e as anotações negativas (tipo, quantidade e
            valor). O PDF não fica guardado. A idade conta da data em que o Serasa emitiu o relatório: passando de
            ${d.regras ? `${d.regras.serasa_validade_dias} dias` : "a validade definida em Configurar"}, aparece como
            desatualizado. Os dados ficam só no site e entram no retrato das próximas reanálises do cliente.</li>
          <li><b>Rentabilidade</b> (com cliente escolhido): as mesmas contas do indicador da página CRM. Lucro bruto =
            faturamento − custo industrial × volume, por produto e mês, das vendas faturadas ao cliente, de qualquer
            vendedor, do primeiro mês da rentabilidade do CRM até o último mês com custo (os custos ficam em CRM ›
            Configurar). Não muda com os filtros de mês, ano e vendedor. Margem bruta = lucro bruto ÷ faturamento dos
            produtos com custo; o produto sem custo aparece no faturamento, mas fica fora do lucro e da margem.
            <b>Faixa no CRM:</b> os clientes do CRM (os ativos da carteira das equipes do CRM, com a primeira compra há
            mais de um mês) divididos em 5 faixas iguais pelo lucro bruto; a 1ª é a dos 20% de maior lucro, e cada faixa
            dá os pontos da rentabilidade na nota do CRM. Quem está fora do CRM tem o lucro, mas não tem faixa. Com
            vários clientes, os valores somam. A rentabilidade não muda o parecer do limite novo.</li>
          <li><b>Cores:</b> verde é o que está bom e vermelho o que está ruim, pelo que cada número é comparado:
            pontualidade com ${fmt.pct(d.regra_parecer?.pontual_ok ?? 0.9, 0)}, inadimplência com zero, o que está em
            aberto com o limite, o atraso com ${TOLERANCIA} dias, a idade do Serasa com a validade, o lucro bruto e a
            margem com zero (negativo: vendeu abaixo do custo). O que bate exato fica verde; o que não tem com o que
            comparar (compras, ticket, limite, score, o lucro positivo) fica cinza.</li>
          <li><b>Dias de atraso${d.por_parcela === false ? "" : " (de cada parcela)"}:</b> quitado = quitação − vencimento;
            em aberto = ${fmt.data(d.hoje)} (o dia da extração dos dados) − vencimento. Negativo = antes do vencimento.</li>
          <li><b>Tabela:</b> ${d.por_parcela === false ? "um título por linha." : `uma linha por parcela. O boleto de várias
            parcelas aparece agrupado: a linha do boleto, com a nota, o prazo, o valor total e o já pago, e as parcelas logo
            abaixo, ligadas pelo fio laranja.`} Clique no nome de uma coluna para ordenar; de novo, para inverter. As
            colunas clicadas antes continuam valendo para desempatar (até 3: o número ao lado da seta diz a vez de cada
            uma). A ordem vale para todos os títulos do filtro, não só para os que aparecem.${d.por_parcela === false ? "" : `
            Valor e valor já pago ordenam pelo boleto inteiro; vencimento, quitação, atraso e situação ordenam pelas
            parcelas, e o boleto vem inteiro onde cai a primeira parcela dele (pelo atraso, do maior para o menor, primeiro
            o boleto da parcela mais atrasada). Aparecem até 500 boletos.`}</li>
        </ol>
      </div>
    </details>
  </section>`;
}
