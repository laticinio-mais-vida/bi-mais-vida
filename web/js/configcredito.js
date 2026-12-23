// Configuração da página Reavaliação de Crédito (só administradores): o prazo mínimo entre reanálises do mesmo cliente
// (só um aumento de limite esbarra nele; o administrador pode registrar mesmo assim, e a reanálise fica marcada), os dias
// até os dados do Serasa aparecerem como desatualizados e quem pode gravar o limite e o prazo no ERP (bi/gravacao.py). As
// regras ficam em bi/reanalise.py (ConfigCredito) e valem depois de Salvar.
import { api, esc, icone, toast } from "./util.js";

// chave, título, explicação, mínimo e máximo (em dias)
const CAMPOS = [
  ["intervalo_reanalise_dias", "Prazo mínimo entre reanálises",
    "Depois de uma reanálise do cliente, um aumento de limite só pode ser registrado passados estes dias, contados do dia dela. Redução, corte e manter o limite passam sempre. 0 desliga o bloqueio.", 0, 365],
  ["serasa_validade_dias", "Validade dos dados do Serasa",
    "Dias, contados da emissão do relatório do Serasa, até a página mostrar os dados como desatualizados.", 1, 365],
];

let ctx = null, raiz = null;
let dados = null;          // resposta de /api/credito/config
let orig = null, rasc = null;

export function configCreditoTemAlteracoes() { return !!(rasc && contarAlteracoes() > 0); }

export async function montarConfigCredito(container, contexto) {
  ctx = contexto;
  raiz = container;
  if (rasc && contarAlteracoes() > 0) { render(); return; }
  container.innerHTML = `<div class="config"><div class="esqueleto" style="height:200px"></div><div class="esqueleto" style="height:280px"></div></div>`;
  try {
    carregarDados(await api("/api/credito/config"));
    render();
  } catch (e) {
    container.innerHTML = `<div class="cartao vazio">${icone("alerta")}<p>Não foi possível abrir a configuração: ${esc(e.message)}</p></div>`;
  }
}

function carregarDados(r) {
  dados = r;
  // quem pode gravar no ERP: só as pessoas que ainda têm a página (quem perdeu a página sai ao salvar)
  const tem = new Set((r.pessoas || []).map((p) => p.id));
  const copia = () => ({ ...r.config, gravar_erp: (r.config.gravar_erp || []).filter((id) => tem.has(id)) });
  orig = copia();
  rasc = copia();
}

const mesmaLista = (a, b) => a.length === b.length && [...a].sort((x, y) => x - y).every((v, i) => v === [...b].sort((x, y) => x - y)[i]);
const contarAlteracoes = () => CAMPOS.filter(([k]) => String(rasc[k]) !== String(orig[k])).length
  + (mesmaLista(rasc.gravar_erp, orig.gravar_erp) ? 0 : 1);

function secaoGravar() {
  const pessoas = dados.pessoas || [];
  const linhas = pessoas.map((p) => `<label class="cc-pessoa"><input type="checkbox" data-pessoa="${p.id}"${rasc.gravar_erp.includes(p.id) ? " checked" : ""}>
    <span><b>${esc(p.nome)}</b><small>${esc(p.login)}${p.admin ? " · administrador" : ""}</small></span></label>`).join("");
  return `
    <section class="cartao secao entra" style="--i:2">
      <div class="cartao-cab"><div><h2>${icone("disco")}Quem pode gravar no ERP</h2>
        <p class="sub">As pessoas marcadas veem, na página do cliente, os botões “Registrar reanálise e gravar no ERP” e
          “Gravar no ERP”: eles põem no cadastro do ERP o limite e o prazo da decisão mais recente (a reanálise ou a capa
          de análise). As mesmas pessoas podem fazer a liberação temporária (limite ou prazo só para uma venda, que volta
          ao normal dois dias úteis depois). Aparecem aqui só as pessoas que têm
          a página Reavaliação de Crédito (em <a href="#/usuarios">Usuários</a>). Ninguém vem marcado, nem você.</p></div></div>
      ${pessoas.length ? `<div class="cc-pessoas">${linhas}</div>`
        : `<p class="cr-hist-vazio">Ninguém tem a página Reavaliação de Crédito ainda.</p>`}
      <p class="cc-gravar-nota">${icone("info")}<span>O painel muda só o limite e o prazo, e guarda quem pediu cada gravação, com o
        antes e o depois. A gravação também precisa estar ligada no coletor (a máquina que fala com o ERP); enquanto
        não estiver, o botão aparece e avisa.${dados.ativo ? "" : " Neste computador ninguém grava: a gravação é pedida no site."}</span></p>
    </section>`;
}

function render() {
  raiz.innerHTML = `
  <div class="config">
    <aside class="cartao config-menu entra" style="--i:0">
      <button type="button" class="ativa">${icone("cadeado")}Regras do crédito</button>
      <div class="dica">${icone("info")} As regras valem assim que você salvar, para todos os clientes. Cada pessoa vê só os
        clientes dos vendedores do acesso dela, escolhidos em <a href="#/usuarios">Usuários</a>.
        ${dados.ativo ? "" : "Neste computador as reanálises e os dados do Serasa não ficam gravados: estas regras valem no site."}</div>
    </aside>
    <div class="cc-secoes">
    <section class="cartao secao entra" style="--i:1">
      <div class="cartao-cab"><div><h2>${icone("cadeado")}Bloqueios e validade</h2>
        <p class="sub">O prazo mínimo vale para quem registra reanálises na página de crédito. Como administrador, você pode
          registrar um aumento dentro do prazo marcando “Registrar mesmo assim”, e a reanálise fica marcada como “passou
          do bloqueio”.</p></div></div>
      <div class="sug-regras">
        ${CAMPOS.map(([k, titulo, dica, min, max]) => `<label class="sug-campo"><span class="r"><b>${titulo}</b><small>${dica}</small></span>
          <span class="campo sem-seta"><input type="number" min="${min}" max="${max}" step="1" inputmode="numeric" data-k="${k}"
            value="${esc(String(rasc[k] ?? ""))}" aria-label="${esc(titulo)}, em dias"></span><em>dias</em></label>`).join("")}
      </div>
      <p class="form-erro" id="cc-erro" hidden></p>
    </section>
    ${secaoGravar()}
    </div>
  </div>
  <div class="barra-salvar" id="cc-barra">
    <span id="cc-n">Alterações não salvas</span>
    <button class="btn" id="cc-descartar">Descartar</button>
    <button class="btn primario" id="cc-salvar">${icone("disco")}Salvar alterações</button>
  </div>`;
  raiz.querySelectorAll("[data-k]").forEach((inp) => inp.addEventListener("input", () => {
    rasc[inp.dataset.k] = inp.value.trim();
    atualizarBarra();
  }));
  raiz.querySelectorAll("[data-pessoa]").forEach((cx) => cx.addEventListener("change", () => {
    const id = Number(cx.dataset.pessoa);
    rasc.gravar_erp = cx.checked ? [...rasc.gravar_erp, id] : rasc.gravar_erp.filter((x) => x !== id);
    atualizarBarra();
  }));
  raiz.querySelector("#cc-salvar").addEventListener("click", salvar);
  raiz.querySelector("#cc-descartar").addEventListener("click", () => { rasc = { ...orig, gravar_erp: [...orig.gravar_erp] }; render(); });
  atualizarBarra();
}

function atualizarBarra() {
  const n = contarAlteracoes();
  raiz.querySelector("#cc-barra").classList.toggle("visivel", n > 0);
  raiz.querySelector("#cc-n").textContent = n === 1 ? "1 alteração não salva" : `${n} alterações não salvas`;
}

function erro(msg) {
  const el = raiz.querySelector("#cc-erro");
  if (el) { el.textContent = msg; el.hidden = false; }
  toast(msg, "erro");
}

async function salvar() {
  const btn = raiz.querySelector("#cc-salvar");
  btn.disabled = true;
  try {
    carregarDados(await api("/api/credito/config", { json: { config: rasc } }));
    toast("Regras do crédito salvas");
    ctx.aoSalvar && ctx.aoSalvar();
    render();
  } catch (e) {
    erro(e.message);
  } finally {
    btn.disabled = false;
  }
}
