// Barra lateral com as páginas do painel. Recolhida mostra só os ícones (o nome aparece ao passar o mouse);
// expandida mostra os nomes. Lembra a escolha neste navegador. No celular vira uma gaveta que abre pelo
// botão de menu do topo e fecha ao escolher a página, tocar fora ou apertar Esc.
//
// Pastas por setor (só para o administrador, que vê todos os setores): cada página diz o seu setor em data-setor
// (index.html) e vai para a pasta dele, que abre e fecha ao clicar. Página sem setor (Assistente, Gestão) é comum e
// fica solta. Quem não é administrador vê a lista simples, só com as páginas que pode abrir.
import { guardar, ler, preencherIcones } from "./util.js";

const CHAVE = "mv-lateral";
const CHAVE_PASTAS = "mv-lateral-pastas"; // { setor: aberta }
// Os setores, na ordem das pastas. Um setor novo entra aqui e nas páginas dele (data-setor); sem página, não vira pasta.
const SETORES = {
  comercial: { rotulo: "Comercial", icone: "pasta" },
};
const celular = () => window.matchMedia("(max-width: 860px)").matches;

export function ligarLateral() {
  const corpo = document.body;
  const alternar = document.getElementById("btn-lateral");
  const menu = document.getElementById("btn-menu");
  const fundo = document.getElementById("lateral-fundo");

  const expandir = (aberta) => {
    corpo.classList.toggle("lateral-aberta", aberta);
    alternar.setAttribute("aria-expanded", String(aberta));
    alternar.setAttribute("aria-label", aberta ? "Recolher o menu" : "Expandir o menu");
    alternar.title = aberta ? "Recolher o menu" : "Expandir o menu";
  };
  const abrirGaveta = () => {
    corpo.classList.add("lateral-gaveta");
    fundo.hidden = false;
    menu.setAttribute("aria-expanded", "true");
    [...document.querySelectorAll(".lateral-item:not([hidden])")].find((a) => a.offsetParent)?.focus(); // o 1º visível: não o de pasta fechada
  };
  const fecharGaveta = () => {
    if (!corpo.classList.contains("lateral-gaveta")) return;
    corpo.classList.remove("lateral-gaveta");
    fundo.hidden = true;
    menu.setAttribute("aria-expanded", "false");
  };

  // primeira visita: aberta em telas largas, recolhida nas menores
  expandir(ler(CHAVE, window.innerWidth >= 1280));
  requestAnimationFrame(() => corpo.classList.add("lateral-pronta")); // sem animação ao carregar a página

  alternar.addEventListener("click", () => {
    if (celular()) return fecharGaveta();
    const aberta = !corpo.classList.contains("lateral-aberta");
    expandir(aberta);
    guardar(CHAVE, aberta);
  });
  menu.addEventListener("click", abrirGaveta);
  fundo.addEventListener("click", fecharGaveta);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && corpo.classList.contains("lateral-gaveta")) { fecharGaveta(); menu.focus(); }
  });
  document.querySelectorAll(".lateral-item").forEach((a) => a.addEventListener("click", fecharGaveta));
  window.matchMedia("(max-width: 860px)").addEventListener("change", fecharGaveta);
}

export function marcarPagina(rota) {
  document.querySelectorAll(".lateral-item").forEach((a) => {
    const ativa = a.dataset.rota === rota;
    a.classList.toggle("ativa", ativa);
    if (ativa) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  // a pasta da página aberta abre sozinha (sem gravar: a escolha da pessoa continua valendo nas outras visitas)
  const pasta = document.querySelector(".lateral-item.ativa")?.closest(".lateral-pasta");
  if (pasta) definirPasta(pasta, true);
}

function definirPasta(pasta, aberta) {
  pasta.classList.toggle("aberta", aberta);
  pasta.querySelector(".lateral-pasta-itens").hidden = !aberta;
  pasta.querySelector(".lateral-pasta-cab").setAttribute("aria-expanded", String(aberta));
}

// Agrupa as páginas por setor em pastas. Chamar depois de mostrarPaginas e antes de marcarPagina. Só administrador.
export function montarPastas(admin) {
  if (!admin) return;
  const nav = document.querySelector(".lateral-nav");
  const abertas = ler(CHAVE_PASTAS, {});
  for (const [setor, { rotulo, icone }] of Object.entries(SETORES)) {
    const itens = [...nav.querySelectorAll(`.lateral-item[data-setor="${setor}"]`)];
    if (!itens.length || nav.querySelector(`.lateral-pasta[data-setor="${setor}"]`)) continue;
    const pasta = document.createElement("div");
    pasta.className = "lateral-pasta";
    pasta.dataset.setor = setor;
    pasta.innerHTML = `<button type="button" class="lateral-item lateral-pasta-cab" aria-controls="pasta-${setor}" aria-expanded="false">
        <span data-icone="${icone}"></span><span class="rotulo">${rotulo}</span><span class="pasta-seta" data-icone="setaBaixo"></span></button>
      <div class="lateral-pasta-itens" id="pasta-${setor}" hidden></div>`;
    itens[0].before(pasta); // no lugar da primeira página do setor
    const lista = pasta.querySelector(".lateral-pasta-itens");
    itens.forEach((a) => lista.appendChild(a)); // mover mantém os cliques ligados em ligarLateral
    preencherIcones(pasta);
    pasta.hidden = itens.every((a) => a.hidden);
    definirPasta(pasta, Boolean(abertas[setor]));
    pasta.querySelector(".lateral-pasta-cab").addEventListener("click", () => {
      const aberta = lista.hidden;
      definirPasta(pasta, aberta);
      guardar(CHAVE_PASTAS, { ...ler(CHAVE_PASTAS, {}), [setor]: aberta });
    });
  }
}

// Esconde as páginas que o usuário não pode abrir (o servidor também barra os dados delas).
export function mostrarPaginas(permitidas) {
  document.querySelectorAll(".lateral-item[data-pagina]").forEach((a) => { a.hidden = !permitidas.includes(a.dataset.pagina); });
}
