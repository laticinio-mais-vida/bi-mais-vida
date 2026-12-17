// Página Sincronização: quando os dados do ERP chegaram ao site, o que o coletor está fazendo e o pedido de uma leitura
// na hora (só administradores). As regras ficam em bi/sincronizacao.py. A barra de andamento é calculada aqui, pelo
// relógio: o pedido esperando o coletor ocupa o começo, a leitura avança pelo tempo gasto sobre o tempo da última
// leitura (o coletor informa) e o envio ao site ocupa o fim.
import { api, esc, fmt, icone, toast } from "./util.js";

const ESPERA_PEDIDO = 30; // segundos que o coletor costuma levar para pegar o pedido (ele pergunta a cada 20)
const FATIA = { aguardando: [0, 6], lendo: [6, 94], enviando: [94, 98] }; // o pedaço da barra de cada etapa, em %
const RAPIDO = 3000, LENTO = 15000; // de quanto em quanto a página pergunta ao site: com e sem sincronização em andamento
const ABERTAS = ["aguardando", "lendo", "enviando"];

const SITUACOES = {
  em_dia: ["ok", "certo", "Em dia", () => "Os dados do site são os da última leitura do ERP."],
  sincronizando: ["andando", "atualizar", "Sincronizando", () => "Há uma leitura do ERP em andamento. Os dados novos entram sozinhos quando ela terminar."],
  sem_sinal: ["ruim", "alerta", "Coletor sem sinal", (d) => `O último sinal do coletor foi ${d.coletor ? quando(d.coletor.sinal_em) : "antes de o site reiniciar"}. Ele pode estar parado (o TI para o coletor para atualizar o ERP) ou sem internet. Os dados do site continuam os da última leitura.`],
  falha: ["atencao", "alerta", "Falhou, vai tentar de novo", (d) => `${frase(d.coletor.erro)}${d.coletor.nova_tentativa ? ` Nova tentativa ${quando(d.coletor.nova_tentativa)}.` : ""}`],
  atrasado: ["atencao", "relogio", "Atrasado", () => "Passou um horário da agenda e os dados novos ainda não chegaram ao site."],
  sem_coletor: ["neutro", "info", "Sem coletor", () => "Os dados deste site chegam do computador da empresa, e nenhum coletor deu sinal."],
};
const ORIGENS = {
  agenda: () => "Agenda",
  pedido: (x) => `Pedido de ${esc(x.pedido_por || "alguém")}${x.pedido_em ? `, ${quando(x.pedido_em)}` : ""}`,
  manual: () => "No servidor, à mão",
  pc: () => "Computador da empresa",
};
const RESULTADOS = {
  feito: ["ok", "Feita"], falhou: ["ruim", "Falhou"], expirado: ["neutro", "Pedido expirou"], recusado: ["neutro", "Recusado"],
  aguardando: ["andando", "Esperando o coletor"], lendo: ["andando", "Lendo o ERP"], enviando: ["andando", "Enviando ao site"],
};

let ctx = null, raiz = null;
let dados = null;     // resposta de /api/sincronizacao
let desvio = 0;       // relógio deste navegador − relógio do site, em ms (as horas da página são as do site)
let consulta = null;  // o temporizador da próxima pergunta ao site
let pulso = null;     // o temporizador que anda a barra e os "há X segundos"
let pedindo = false;
let desenhado = null; // o retrato do que está na tela: a página só é redesenhada quando ele muda

// O que muda o desenho da página. O relógio, o "último sinal há X" e a consulta em que a leitura está ficam de fora:
// quem os atualiza é bater(), sem redesenhar (a barra não pisca a cada resposta do site).
const retrato = (d) => JSON.stringify([d.modo, d.admin, d.situacao, d.pode_pedir, d.motivo, d.dados, d.historico, pedindo,
  d.coletor && { ...d.coletor, sinal_em: null }, d.andamento && { ...d.andamento, consultas: null, total: null }]);
const ms = (iso) => new Date(iso).getTime();
const agoraSite = () => Date.now() - desvio;
const frase = (t) => { const s = String(t || "").trim(); return s ? esc(s.charAt(0).toUpperCase() + s.slice(1)) + (/[.!?]$/.test(s) ? "" : ".") : ""; };

// "hoje às 12:30", "ontem às 19:06", "amanhã às 06:30" ou "14/12 às 06:36"
function quando(iso) {
  if (!iso) return "—";
  const d = new Date(iso), hoje = new Date(agoraSite());
  const dias = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate())) / 864e5);
  const dia = { "-1": "ontem", 0: "hoje", 1: "amanhã" }[dias] || fmt.dataCurta(iso.slice(0, 10));
  return esc(`${dia} às ${iso.slice(11, 16)}`); // vai para o HTML: nada que vem do servidor entra sem o escape
}

function duracao(seg) {
  if (seg == null || isNaN(seg)) return "—";
  const s = Math.max(0, Math.round(seg));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60), r = s % 60;
  return m < 60 ? (r ? `${m} min ${r} s` : `${m} min`) : `${Math.floor(m / 60)} h ${m % 60} min`;
}

const tamanho = (bytes) => (bytes ? `${fmt.num(bytes / 1e6, 1)} MB` : "—");

// Onde a barra está, pelo relógio do site.
function progresso(a) {
  const agora = agoraSite();
  if (a.fase === "aguardando") {
    const t = (agora - ms(a.pedido_em)) / 1000, [de, ate] = FATIA.aguardando;
    return { pct: de + (ate - de) * Math.min(1, t / ESPERA_PEDIDO), etapa: 0, t };
  }
  const t = a.inicio ? (agora - ms(a.inicio)) / 1000 : 0;
  if (a.fase === "enviando") return { pct: FATIA.enviando[1], etapa: 2, t };
  const esperado = a.esperado || 360, [de, ate] = FATIA.lendo;
  // Dentro do tempo de costume, anda com o relógio; passou dele, anda cada vez mais devagar, sem chegar ao fim.
  const f = t <= esperado ? 0.92 * (t / esperado) : 0.92 + 0.08 * (1 - Math.exp(-(t - esperado) / esperado));
  return { pct: de + (ate - de) * Math.max(0, f), etapa: 1, t };
}

function textosDoAndamento(a, p) {
  if (a.fase === "aguardando") return ["Esperando o coletor pegar o pedido", `${duracao(p.t)} · ele confere a cada 20 segundos`];
  if (a.fase === "enviando") return ["Enviando os dados ao site", `${duracao(p.t)} desde o começo da leitura`];
  const esperado = a.esperado || 360;
  const onde = a.total && a.consultas != null ? ` · consulta ${Math.min(a.consultas + 1, a.total)} de ${a.total}` : "";
  const tempo = p.t > esperado * 1.25 ? `${duracao(p.t)} · está demorando mais que o costume (${duracao(esperado)})`
    : `${duracao(p.t)} de uns ${duracao(esperado)}`;
  return [`Lendo o ERP${onde}`, tempo];
}

const comoComecou = (a) => (a.origem === "pedido" ? `Pedido de ${esc(a.pedido_por || "alguém")}${a.pedido_em ? `, ${quando(a.pedido_em)}` : ""}`
  : a.origem === "manual" ? "Leitura iniciada à mão no servidor" : `Leitura da agenda${a.inicio ? ` das ${esc(a.inicio.slice(11, 16))}` : ""}`);

export async function montarSincronizacao(container, contexto) {
  ctx = contexto;
  raiz = container;
  parar();
  if (!dados) container.innerHTML = `<div class="sinc"><div class="esqueleto" style="height:260px"></div><div class="esqueleto" style="height:320px"></div></div>`;
  else render();
  await perguntar();
  pulso = setInterval(bater, 500);
}

function parar() {
  clearTimeout(consulta);
  clearInterval(pulso);
  consulta = pulso = null;
}

// Pergunta ao site e marca a próxima pergunta. Para sozinha quando a pessoa sai da página (ela remonta ao voltar).
async function perguntar() {
  clearTimeout(consulta);
  if (!raiz || raiz.hidden) return parar();
  try {
    receber(await api("/api/sincronizacao"));
  } catch (e) {
    if (!dados) raiz.innerHTML = `<div class="cartao vazio">${icone("alerta")}<p>Não foi possível abrir a sincronização: ${esc(e.message)}</p></div>`;
  }
  consulta = setTimeout(perguntar, dados?.andamento ? RAPIDO : LENTO);
}

function receber(novo) {
  const antes = dados;
  dados = novo;
  if (novo.agora) desvio = Date.now() - ms(novo.agora);
  // A sincronização que estava em andamento acabou: avisa e manda o painel conferir os dados novos (rodapé, páginas).
  if (antes?.andamento && !novo.andamento) {
    const fim = (novo.historico || []).find((x) => x.id === antes.andamento.id);
    if (fim?.situacao === "feito") { toast("Sincronização concluída: os dados do site são os de agora"); ctx.aoReceber?.(); }
    else if (fim && !ABERTAS.includes(fim.situacao)) toast(`A sincronização não foi até o fim: ${fim.erro || (RESULTADOS[fim.situacao] || ["", "falhou"])[1].toLowerCase()}`, "erro");
  }
  if (retrato(novo) !== desenhado) render();
  else bater();
}

function render() {
  desenhado = retrato(dados);
  if (dados.modo !== "vps") return renderLocal();
  const d = dados, [cor, ic, nome, detalhe] = SITUACOES[d.situacao] || SITUACOES.em_dia;
  const a = d.andamento;
  const botao = d.admin
    ? `<button type="button" class="btn primario" id="sinc-pedir" ${d.pode_pedir && !pedindo ? "" : "disabled"}>${icone("atualizar")}Sincronizar agora</button>`
    : "";
  const motivo = !d.admin ? "Só administradores pedem uma sincronização na hora."
    : d.pode_pedir || a ? "" : `Agora não dá para pedir: ${esc(d.motivo || "")}.`;
  raiz.innerHTML = `
  <div class="sinc">
    <section class="cartao sinc-topo">
      <div class="sinc-cab">
        <div>
          <span class="sinc-selo ${cor}${a ? " girando" : ""}">${icone(ic)}${nome}</span>
          <p class="sinc-detalhe">${detalhe(d)}</p>
        </div>
        <div class="sinc-acao">${botao}${motivo ? `<small>${motivo}</small>` : ""}</div>
      </div>
      ${a ? renderAndamento(a) : ""}
      <dl class="sinc-fatos">${fatos(d)}</dl>
    </section>
    <section class="cartao">
      <div class="cartao-cab"><div><h2>${icone("relogio")}Últimas sincronizações</h2>
        <p class="sub">Cada linha é uma leitura do ERP que o coletor fez, pela agenda ou a pedido. Ficam guardadas por 90 dias.</p></div></div>
      ${historico(d.historico || [])}
    </section>
  </div>`;
  raiz.querySelector("#sinc-pedir")?.addEventListener("click", pedir);
  bater();
}

function renderLocal() {
  const d = dados.dados || {};
  raiz.innerHTML = `<div class="sinc"><section class="cartao vazio">${icone("info")}
    <p>Neste computador os dados vêm da cópia do banco do ERP${d.lido_em ? ` (a cópia é de ${esc(fmt.dataHora(d.lido_em))})` : ""}.
    A sincronização com o ERP é feita pelo coletor e aparece no site.</p></section></div>`;
}

function renderAndamento(a) {
  const etapas = [a.origem === "pedido" ? "Pedido" : a.origem === "manual" ? "No servidor" : "Agenda", "Lendo o ERP", "Enviando ao site", "Pronto"];
  const p = progresso(a);
  return `<div class="sinc-andamento">
    <p class="sinc-origem">${comoComecou(a)}</p>
    <ol class="sinc-etapas">${etapas.map((e, i) => `<li class="${i < p.etapa ? "feita" : i === p.etapa ? "atual" : ""}"><span>${i < p.etapa ? icone("visto") : i + 1}</span>${e}</li>`).join("")}</ol>
    <div class="sinc-trilho" id="sinc-trilho" role="progressbar" aria-label="Andamento da sincronização" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(p.pct)}">
      <div class="sinc-enche" id="sinc-enche" style="width:${p.pct.toFixed(1)}%"></div>
    </div>
    <div class="sinc-legenda"><b id="sinc-etapa" aria-live="polite"></b><span id="sinc-tempo"></span><span class="sinc-pct" id="sinc-pct"></span></div>
  </div>`;
}

function fatos(d) {
  const c = d.coletor, dd = d.dados || {};
  const lidos = dd.lido_em
    ? `${dd.origem === "coletor" ? "lidos do ERP" : "da cópia do ERP de"} ${quando(dd.lido_em)}${dd.recebido_em ? ` · chegaram ${quando(dd.recebido_em)}` : ""}`
    : "ainda não chegaram";
  const itens = [["Dados no site", lidos]];
  if (c) {
    itens.push(["Coletor", `<span id="sinc-sinal"></span>`]);
    itens.push(["Próxima leitura", c.proxima ? quando(c.proxima) : "sem horário marcado nos próximos dias"]);
    itens.push(["Horários", esc(c.agenda || "—")]);
    itens.push(["Pedidos na hora", c.intervalo_pedido_min ? `um por vez, ${Number(c.intervalo_pedido_min)} minutos depois do fim da última leitura` : "um por vez"]);
  }
  return itens.map(([t, v]) => `<div><dt>${t}</dt><dd>${v}</dd></div>`).join("");
}

function historico(linhas) {
  if (!linhas.length) return `<div class="vazio">${icone("relogio")}<p>Nenhuma sincronização registrada ainda. A próxima leitura do coletor aparece aqui.</p></div>`;
  return `<div class="tabela-rolagem"><table class="dados sinc-tabela">
    <thead><tr><th>Leitura do ERP</th><th>Chegou ao site</th><th>A leitura levou</th><th>Pacote</th><th>Como começou</th><th>Resultado</th></tr></thead>
    <tbody>${linhas.map((x, i) => {
      const [cor, nome] = RESULTADOS[x.situacao] || ["neutro", x.situacao];
      return `<tr style="--i:${Math.min(i, 12)}">
        <td>${x.inicio ? quando(x.inicio) : "—"}</td>
        <td>${x.recebido_em ? quando(x.recebido_em) : "—"}</td>
        <td>${x.duracao ? duracao(x.duracao) : "—"}</td>
        <td>${tamanho(x.tamanho)}</td>
        <td class="sinc-esq">${(ORIGENS[x.origem] || ORIGENS.agenda)(x)}</td>
        <td class="sinc-esq"><span class="sinc-selo mini ${cor}">${esc(nome)}</span>${x.erro ? `<small class="sinc-erro">${frase(x.erro)}</small>` : ""}</td>
      </tr>`;
    }).join("")}</tbody></table></div>`;
}

// A cada meio segundo: a barra, os tempos e o "último sinal há X".
function bater() {
  if (!raiz || raiz.hidden) return parar();
  if (!dados || dados.modo !== "vps") return;
  const sinal = raiz.querySelector("#sinc-sinal");
  if (sinal && dados.coletor) {
    const seg = Math.max(0, (agoraSite() - ms(dados.coletor.sinal_em)) / 1000);
    sinal.textContent = seg <= 120 ? `ligado · último sinal há ${duracao(seg)}` : `sem sinal desde ${quando(dados.coletor.sinal_em)}`;
  }
  const a = dados.andamento, enche = raiz.querySelector("#sinc-enche");
  if (!a || !enche) return;
  const p = progresso(a), [etapa, tempo] = textosDoAndamento(a, p);
  enche.style.width = `${p.pct.toFixed(1)}%`;
  raiz.querySelector("#sinc-trilho").setAttribute("aria-valuenow", Math.round(p.pct));
  const elEtapa = raiz.querySelector("#sinc-etapa");
  if (elEtapa.textContent !== etapa) elEtapa.textContent = etapa; // só quando muda: o leitor de tela anuncia a etapa
  raiz.querySelector("#sinc-tempo").textContent = tempo;
  raiz.querySelector("#sinc-pct").textContent = `${Math.round(p.pct)}%`;
}

async function pedir() {
  if (pedindo) return;
  if (!confirm("Pedir uma leitura do ERP agora?\n\nEla leva uns 6 minutos e ocupa o servidor do ERP nesse tempo. Os dados novos entram no site sozinhos quando ela terminar.")) return;
  pedindo = true;
  render();
  try {
    receber(await api("/api/sincronizacao/pedir", { method: "POST" }));
    toast("Pedido feito: o coletor começa a ler o ERP em instantes");
  } catch (e) {
    toast(e.message, "erro");
  } finally {
    pedindo = false;
    if (dados) render();
    perguntar();
  }
}
