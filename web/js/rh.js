// Gestão do RH: por enquanto, a agenda de quem está vendo (agenda.js), a mesma da Gestão do Comercial, com as tarefas,
// o kanban e o Google. Quem é do setor RH vê esta página no lugar da Gestão (#/gestao); o administrador, que vê todos
// os setores, abre esta na pasta RH do menu (#/rh) e a do Comercial na Gestão. A agenda é uma só e vem para a página
// aberta. ?dia=<AAAA-MM-DD> abre a agenda nesse dia e ?tarefa=<id>, a janela da tarefa (os links do sino).
import { agendaTemAlteracoes, colocarAgenda } from "./agenda.js";
import { icone } from "./util.js";

let raiz = null, ligado = false, naPagina = false, rota = "rh";

const parametros = () => new URLSearchParams(location.hash.split("?")[1] || "");
const aqui = () => new RegExp(`^#/${rota}(\\?|$)`).test(location.hash);

export function rhTemAlteracoes() {
  return !!raiz?.isConnected && agendaTemAlteracoes();
}

// rota: a do menu em que a página está ("gestao" para quem é do RH, "rh" para o administrador).
export function montarRh(container, { rota: r = "rh" } = {}) {
  rota = r;
  container.innerHTML = `<div class="ge" id="rh-raiz">
    <div class="controles entra" style="--i:0">
      <div class="proj-titulo"><span class="proj-icone">${icone("pessoas")}</span>
        <div><b>Gestão do RH</b><small>Agenda do mês, tarefas e prazos das entregas</small></div></div>
    </div>
    <section class="ge-secao" id="rh-agenda" aria-label="Minha agenda"></section>
  </div>`;
  raiz = container.querySelector("#rh-raiz");
  naPagina = true;
  colocar();
  if (!ligado) {
    ligado = true;
    window.addEventListener("hashchange", aoMudarHash);
  }
}

// Põe a agenda aqui e abre o dia ou a tarefa do link; depois, o link volta a ser o da página.
function colocar() {
  const q = parametros();
  colocarAgenda(raiz.querySelector("#rh-agenda"), { dia: q.get("dia"), tarefa: q.get("tarefa") });
  if (q.get("dia") || q.get("tarefa")) history.replaceState(null, "", `#/${rota}`);
}

// Ao voltar para a página (ou num link do sino com ela aberta), a agenda vem para cá de novo.
function aoMudarHash() {
  if (!aqui()) {
    naPagina = false;
    return;
  }
  if (!naPagina || parametros().get("dia") || parametros().get("tarefa")) {
    naPagina = true;
    colocar();
  }
}
