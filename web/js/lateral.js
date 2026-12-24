// Barra lateral com as páginas do painel. Recolhida mostra só os ícones (o nome aparece ao passar o mouse);
// expandida mostra os nomes. Lembra a escolha neste navegador. No celular vira uma gaveta que abre pelo
// botão de menu do topo e fecha ao escolher a página, tocar fora ou apertar Esc.
//
// Quando as páginas não cabem na altura da tela, a lista rola por dentro (o topo e o rodapé da barra ficam parados).
//
// Cada pessoa escolhe a ordem das páginas, só pelo botão "Organizar o menu" do rodapé da barra: nele, arrasta com o mouse,
// com o dedo (pela alça) ou move com as setas do teclado. Fora dele, as páginas não se arrastam. A ordem fica guardada
// neste navegador, por login; a ordem padrão é a do index.html. A parte de Administração (Usuários e Sincronização) fica
// fora disso, sempre embaixo, e só aparece para quem vê algum item dela.
//
// Pastas por setor (só para o administrador, que vê todos os setores): cada página diz o seu setor em data-setor
// (index.html) e vai para a pasta dele, que abre e fecha ao clicar. Página sem setor (Gestão, Assistente) é comum e fica
// solta. Quem não é administrador vê a lista simples. As pastas são só um jeito de mostrar a ordem da pessoa: a pasta fica
// no lugar da primeira página do setor, com as páginas dele na ordem dela. No modo Organizar as pastas se desfazem (a
// lista fica simples, para arrastar) e no Concluir voltam.
import { guardar, icone, ler } from "./util.js";

const CHAVE = "mv-lateral";
const CHAVE_ORDEM = "mv-lateral-ordem:"; // + login
const CHAVE_PASTAS = "mv-lateral-pastas"; // { setor: aberta }
// Os setores, na ordem em que são montados. Um setor novo entra aqui e nas páginas dele (data-setor); sem página, não
// vira pasta.
const SETORES = {
  comercial: { rotulo: "Comercial", icone: "pasta" },
  rh: { rotulo: "RH", icone: "pessoas" },
};
const LIMIAR = 6; // px que o ponteiro anda apertado antes de começar a arrastar (menos que isso é clique)
const BORDA = 44; // px perto da borda de cima ou de baixo da lista em que ela rola sozinha enquanto se arrasta
const celular = () => window.matchMedia("(max-width: 860px)").matches;
const semMovimento = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const el = {}; // elementos da barra, preenchidos em ligarLateral
let ordemPadrao = []; // as rotas na ordem do index.html
let chaveOrdem = null; // definida em aplicarOrdem, quando o login é conhecido
let organizando = false;
let voltarRecolhida = false; // Organizar abre a barra recolhida; Concluir a recolhe de novo
let comPastas = false; // administrador: as páginas ficam em pastas por setor (montarPastas)
let ordemSolta = []; // as rotas na ordem da pessoa, sem as pastas (agrupar guarda, desagrupar refaz)

// as páginas, na ordem da tela (dentro das pastas também); o cabeçalho da pasta não é página
const itens = () => [...el.paginas.querySelectorAll(".lateral-item[data-rota]")];
const visiveis = () => itens().filter((a) => !a.hidden);
const rotas = (lista) => lista.map((a) => a.dataset.rota);
const padraoVisivel = () => { const v = new Set(rotas(visiveis())); return ordemPadrao.filter((r) => v.has(r)); };
const ehPadrao = () => rotas(visiveis()).join() === padraoVisivel().join();

function expandir(aberta) {
  document.body.classList.toggle("lateral-aberta", aberta);
  el.alternar.setAttribute("aria-expanded", String(aberta));
  el.alternar.setAttribute("aria-label", aberta ? "Recolher o menu" : "Expandir o menu");
  el.alternar.title = aberta ? "Recolher o menu" : "Expandir o menu";
}

function fecharGaveta() {
  if (!document.body.classList.contains("lateral-gaveta")) return;
  organizar(false);
  document.body.classList.remove("lateral-gaveta");
  el.fundo.hidden = true;
  el.menu.setAttribute("aria-expanded", "false");
}

export function ligarLateral() {
  const corpo = document.body;
  Object.assign(el, {
    lateral: document.getElementById("lateral"),
    nav: document.getElementById("lateral-nav"),
    paginas: document.getElementById("lateral-paginas"),
    dica: document.getElementById("lateral-dica"),
    alternar: document.getElementById("btn-lateral"),
    menu: document.getElementById("btn-menu"),
    fundo: document.getElementById("lateral-fundo"),
    organizar: document.getElementById("btn-organizar"),
    padrao: document.getElementById("btn-ordem-padrao"),
  });
  ordemPadrao = rotas(itens());
  // a alça que aparece no modo Organizar: é por ela que o dedo arrasta (o resto do item deixa a lista rolar)
  itens().forEach((a) => a.insertAdjacentHTML("beforeend", `<span class="lateral-alca" aria-hidden="true">${icone("alca")}</span>`));

  const abrirGaveta = () => {
    corpo.classList.add("lateral-gaveta");
    el.fundo.hidden = false;
    el.menu.setAttribute("aria-expanded", "true");
    // o primeiro item à vista: não uma página de pasta fechada
    [...el.lateral.querySelectorAll(".lateral-item:not([hidden])")].find((a) => a.offsetParent)?.focus();
  };

  // primeira visita: aberta em telas largas, recolhida nas menores
  expandir(ler(CHAVE, window.innerWidth >= 1280));
  requestAnimationFrame(() => corpo.classList.add("lateral-pronta")); // sem animação ao carregar a página

  el.alternar.addEventListener("click", () => {
    if (celular()) return fecharGaveta();
    voltarRecolhida = false; // quem mexe na barra durante o Organizar decide como ela fica
    organizar(false);
    const aberta = !corpo.classList.contains("lateral-aberta");
    expandir(aberta);
    guardar(CHAVE, aberta);
  });
  el.menu.addEventListener("click", abrirGaveta);
  el.fundo.addEventListener("click", fecharGaveta);
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (organizando) { organizar(false); el.organizar.focus(); return; }
    if (corpo.classList.contains("lateral-gaveta")) { fecharGaveta(); el.menu.focus(); }
  });
  document.querySelectorAll(".lateral-item[data-rota]").forEach((a) => a.addEventListener("click", fecharGaveta));
  window.matchMedia("(max-width: 860px)").addEventListener("change", fecharGaveta);

  el.organizar.addEventListener("click", () => organizar(!organizando));
  el.padrao.addEventListener("click", () => {
    comAnimacao(() => ordenar(ordemPadrao));
    salvarOrdem();
    el.organizar.focus(); // o botão Voltar à ordem padrão some
  });

  ligarRolagem();
  ligarRotulos();
  ligarArrastar();
}

// ---------- rolagem ----------
function ligarRolagem() {
  // A barra de rolagem ocupa a folga da direita: os itens ficam da mesma largura com ou sem ela.
  const medir = () => {
    const barra = el.nav.offsetWidth - el.nav.clientWidth;
    el.nav.style.paddingRight = barra ? `${Math.max(2, 14 - barra)}px` : "";
  };
  new ResizeObserver(medir).observe(el.nav);
}

// Deixa o item à vista dentro da lista (a página aberta, o que se move com o teclado).
function mostrarItem(a) {
  const r = a.getBoundingClientRect(), n = el.nav.getBoundingClientRect();
  if (r.top < n.top) el.nav.scrollTop -= n.top - r.top + 8;
  else if (r.bottom > n.bottom) el.nav.scrollTop += r.bottom - n.bottom + 8;
}

// Na barra recolhida, o nome aparece numa etiqueta ao lado do ícone. Ela é fixa na tela (a lista que rola cortaria uma
// etiqueta presa ao item), então a altura dela vem do item, medida ao passar o mouse ou focar e a cada rolagem.
function ligarRotulos() {
  const medir = (a) => {
    if (a) a.style.setProperty("--rotulo-y", `${a.getBoundingClientRect().top + a.offsetHeight / 2}px`);
  };
  el.lateral.addEventListener("pointerover", (e) => medir(e.target.closest(".lateral-item")));
  el.lateral.addEventListener("focusin", (e) => medir(e.target.closest(".lateral-item")));
  el.nav.addEventListener("scroll", () => medir(el.lateral.querySelector(".lateral-item:hover, .lateral-item:focus-visible")),
    { passive: true });
}

// ---------- ordem das páginas ----------
// Põe as páginas na ordem salva por esta pessoa neste navegador.
export function aplicarOrdem(login) {
  chaveOrdem = CHAVE_ORDEM + login;
  const salva = ler(chaveOrdem, null);
  if (Array.isArray(salva)) ordenar(mesclar(salva));
  mostrarBotoes();
}

// A ordem salva, sem as páginas que não existem mais; as que ela não conhece (criadas depois que a pessoa organizou)
// entram logo depois da que vem antes delas na ordem padrão.
function mesclar(salva) {
  const ordem = salva.filter((r, i) => ordemPadrao.includes(r) && salva.indexOf(r) === i);
  ordemPadrao.forEach((r, i) => {
    if (ordem.includes(r)) return;
    const antes = ordemPadrao.slice(0, i).reverse().find((x) => ordem.includes(x));
    ordem.splice(antes ? ordem.indexOf(antes) + 1 : 0, 0, r);
  });
  return ordem;
}

function ordenar(ordem) {
  desagrupar();
  const porRota = new Map(itens().map((a) => [a.dataset.rota, a]));
  ordem.forEach((r) => el.paginas.appendChild(porRota.get(r)));
  agrupar();
}

// Guarda a ordem que a pessoa vê; voltando à padrão, apaga a guardada (e segue a padrão se ela mudar um dia).
function salvarOrdem() {
  if (chaveOrdem) {
    if (ehPadrao()) { try { localStorage.removeItem(chaveOrdem); } catch { /* sem armazenamento */ } }
    else guardar(chaveOrdem, rotas(itens()));
  }
  mostrarBotoes();
}

function mostrarBotoes() {
  el.padrao.hidden = !organizando || ehPadrao();
}

// Muda a ordem e anima os itens que trocaram de lugar, do lugar antigo para o novo.
function comAnimacao(mudar, exceto = null) {
  const antes = new Map(visiveis().map((a) => [a, a.offsetTop]));
  mudar();
  if (semMovimento()) return;
  antes.forEach((topo, a) => {
    const d = topo - a.offsetTop;
    if (d && a !== exceto) {
      a.animate([{ transform: `translateY(${d}px)` }, { transform: "none" }], { duration: 180, easing: "cubic-bezier(.2, .8, .2, 1)" });
    }
  });
}

// Troca o item de lugar com o vizinho visível. Quem anda no DOM é o vizinho: o item continua com o foco e com o
// ponteiro preso a ele (tirar o item do lugar soltaria os dois).
function trocar(a, vizinho) {
  if (vizinho.offsetTop < a.offsetTop) el.paginas.insertBefore(vizinho, a.nextElementSibling);
  else el.paginas.insertBefore(vizinho, a);
}

// Modo Organizar: os itens mostram a alça, o clique não abre a página e as setas do teclado movem o item com foco.
function organizar(ligar) {
  if (ligar === organizando) return;
  organizando = ligar;
  if (ligar) desagrupar(); // arrasta na lista simples
  else agrupar();
  if (ligar && !celular() && !document.body.classList.contains("lateral-aberta")) { voltarRecolhida = true; expandir(true); }
  else if (!ligar && voltarRecolhida) { voltarRecolhida = false; expandir(false); }
  document.body.classList.toggle("lateral-organizando", ligar);
  el.organizar.setAttribute("aria-pressed", String(ligar));
  el.organizar.innerHTML = ligar
    ? `${icone("visto")}<span class="rotulo">Concluir</span>`
    : `${icone("ordenar")}<span class="rotulo">Organizar o menu</span>`;
  el.dica.hidden = !ligar;
  mostrarBotoes();
}

function ligarArrastar() {
  const pai = el.paginas;
  let toque = null; // o ponteiro apertado num item: { a, id, x0, y0, y, pega, arrastando }
  let quadro = 0;

  // No modo Organizar o link não se arrasta pelo navegador e o clique não abre a página.
  pai.addEventListener("dragstart", (e) => { if (organizando) e.preventDefault(); });
  pai.addEventListener("click", (e) => {
    if (!organizando) return;
    e.preventDefault();
    e.stopPropagation();
  }, true);

  pai.addEventListener("keydown", (e) => {
    if (!organizando || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
    const a = e.target.closest(".lateral-item");
    if (!a) return;
    e.preventDefault();
    const vis = visiveis();
    const vizinho = vis[vis.indexOf(a) + (e.key === "ArrowUp" ? -1 : 1)];
    if (!vizinho) return;
    comAnimacao(() => trocar(a, vizinho));
    mostrarItem(a);
    salvarOrdem();
  });

  pai.addEventListener("pointerdown", (e) => {
    const a = e.target.closest(".lateral-item");
    // Só no modo Organizar. O mouse pega o item em qualquer ponto; o dedo (ou a caneta) só pela alça, e no resto do
    // item rola a lista.
    if (!organizando || !a || toque || e.button !== 0) return;
    if (e.pointerType !== "mouse" && !e.target.closest(".lateral-alca")) return;
    toque = { a, id: e.pointerId, x0: e.clientX, y0: e.clientY, y: e.clientY, arrastando: false };
    window.addEventListener("pointermove", mover);
    window.addEventListener("pointerup", soltar);
    window.addEventListener("pointercancel", soltar);
  });

  function mover(e) {
    if (e.pointerId !== toque.id) return;
    toque.y = e.clientY;
    if (toque.arrastando || Math.hypot(e.clientX - toque.x0, e.clientY - toque.y0) < LIMIAR) return;
    toque.arrastando = true;
    toque.pega = toque.y0 - toque.a.getBoundingClientRect().top; // a altura em que o item foi pego
    try { toque.a.setPointerCapture(toque.id); } catch { /* o ponteiro já foi solto */ }
    toque.a.classList.add("arrastando");
    document.body.classList.add("lateral-arrastando");
    quadro = requestAnimationFrame(passo);
  }

  // A cada quadro: rola a lista se o ponteiro está perto da borda, põe o item sob o ponteiro e troca de lugar com o
  // vizinho cujo meio ele passou.
  function passo() {
    const { a } = toque;
    const n = el.nav.getBoundingClientRect();
    if (toque.y < n.top + BORDA) el.nav.scrollTop -= Math.ceil((n.top + BORDA - toque.y) / 4);
    else if (toque.y > n.bottom - BORDA) el.nav.scrollTop += Math.ceil((toque.y - n.bottom + BORDA) / 4);

    // A troca segue o ponteiro (para levar ao primeiro ou ao último lugar, basta passar do meio dele); o desenho do
    // item fica entre o primeiro e o último lugar da lista.
    const livre = toque.y - pai.getBoundingClientRect().top - toque.pega;
    const centro = livre + a.offsetHeight / 2;
    const topos = visiveis().map((v) => v.offsetTop);
    for (;;) {
      const vis = visiveis();
      const i = vis.indexOf(a);
      const ant = vis[i - 1], prox = vis[i + 1];
      if (ant && centro < ant.offsetTop + ant.offsetHeight / 2) comAnimacao(() => trocar(a, ant), a);
      else if (prox && centro > prox.offsetTop + prox.offsetHeight / 2) comAnimacao(() => trocar(a, prox), a);
      else break;
    }
    const topo = Math.min(Math.max(...topos), Math.max(Math.min(...topos), livre));
    a.style.translate = `0 ${topo - a.offsetTop}px`;
    quadro = requestAnimationFrame(passo);
  }

  function soltar(e) {
    if (e.pointerId !== toque.id) return;
    window.removeEventListener("pointermove", mover);
    window.removeEventListener("pointerup", soltar);
    window.removeEventListener("pointercancel", soltar);
    const { a, arrastando } = toque;
    toque = null;
    if (!arrastando) return;
    cancelAnimationFrame(quadro);
    const de = a.style.translate;
    a.style.translate = "";
    a.classList.remove("arrastando");
    document.body.classList.remove("lateral-arrastando");
    if (de && !semMovimento()) a.animate([{ translate: de }, { translate: "0 0" }], { duration: 160, easing: "ease-out" });
    salvarOrdem();
  }
}

export function marcarPagina(rota) {
  let ativa = null;
  document.querySelectorAll(".lateral-item[data-rota]").forEach((a) => {
    const esta = a.dataset.rota === rota;
    a.classList.toggle("ativa", esta);
    if (esta) { a.setAttribute("aria-current", "page"); ativa = a; }
    else a.removeAttribute("aria-current");
  });
  if (!ativa) return;
  // a pasta da página aberta abre sozinha (sem gravar: a escolha da pessoa continua valendo nas outras visitas)
  const pasta = ativa.closest(".lateral-pasta");
  if (pasta) definirPasta(pasta, true);
  mostrarItem(ativa); // depois de abrir a pasta: fechada, a página não tem lugar na tela
}

// ---------- pastas por setor ----------
// Liga as pastas para o administrador. Chamar depois de mostrarPaginas; aplicarOrdem e marcarPagina refazem as pastas.
export function montarPastas(admin) {
  comPastas = admin;
  agrupar();
}

function definirPasta(pasta, aberta) {
  pasta.classList.toggle("aberta", aberta);
  pasta.querySelector(".lateral-pasta-itens").hidden = !aberta;
  pasta.querySelector(".lateral-pasta-cab").setAttribute("aria-expanded", String(aberta));
}

// Põe as páginas de cada setor numa pasta, no lugar da primeira delas, na ordem em que estão na lista. A pasta junta
// páginas que não estavam lado a lado e muda a ordem delas na tela; a ordem da pessoa fica guardada em ordemSolta.
function agrupar() {
  if (!comPastas || organizando) return;
  desagrupar();
  ordemSolta = rotas(itens());
  const abertas = ler(CHAVE_PASTAS, {});
  for (const [setor, { rotulo, icone: ic }] of Object.entries(SETORES)) {
    const doSetor = itens().filter((a) => a.dataset.setor === setor);
    if (!doSetor.length) continue;
    const pasta = document.createElement("div");
    pasta.className = "lateral-pasta";
    pasta.dataset.setor = setor;
    pasta.innerHTML = `<button type="button" class="lateral-item lateral-pasta-cab" aria-controls="pasta-${setor}" aria-expanded="false">`
      + `${icone(ic)}<span class="rotulo">${rotulo}</span><span class="pasta-seta">${icone("setaBaixo")}</span></button>`
      + `<div class="lateral-pasta-itens" id="pasta-${setor}" hidden></div>`;
    doSetor[0].before(pasta);
    const lista = pasta.querySelector(".lateral-pasta-itens");
    doSetor.forEach((a) => lista.appendChild(a)); // mover mantém os cliques ligados em ligarLateral
    pasta.hidden = doSetor.every((a) => a.hidden);
    definirPasta(pasta, Boolean(abertas[setor]) || Boolean(lista.querySelector(".ativa")));
    pasta.querySelector(".lateral-pasta-cab").addEventListener("click", () => {
      const aberta = lista.hidden;
      definirPasta(pasta, aberta);
      guardar(CHAVE_PASTAS, { ...ler(CHAVE_PASTAS, {}), [setor]: aberta });
    });
  }
}

// Desfaz as pastas: as páginas voltam soltas para a lista, na ordem da pessoa (a de antes de agrupar).
function desagrupar() {
  const pastas = el.paginas.querySelectorAll(".lateral-pasta");
  if (!pastas.length) return;
  const porRota = new Map(itens().map((a) => [a.dataset.rota, a]));
  pastas.forEach((p) => p.remove());
  ordemSolta.forEach((r) => el.paginas.appendChild(porRota.get(r)));
}

// Esconde as páginas que o usuário não pode abrir (o servidor também barra os dados delas).
export function mostrarPaginas(permitidas) {
  document.querySelectorAll(".lateral-item[data-pagina]").forEach((a) => { a.hidden = !permitidas.includes(a.dataset.pagina); });
  document.querySelectorAll(".lateral-pasta").forEach((p) => { p.hidden = !p.querySelector(".lateral-item[data-rota]:not([hidden])"); });
  // A parte de Administração: Usuários já foi mostrado ou escondido pelo papel (conta.js); sem nenhum item, some inteira.
  document.querySelectorAll(".lateral-grupo").forEach((g) => { g.hidden = !g.querySelector(".lateral-item:not([hidden])"); });
}

// A primeira página da barra, na ordem desta pessoa.
export const primeiraPagina = () => visiveis()[0]?.dataset.rota;
