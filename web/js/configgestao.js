// Configuração da página Gestão (só administradores), área por área:
// - os dias de atendimento, em que dias da semana o vendedor pode atender a área (um ou mais). Na efetividade das
//   campanhas, a semana conta num dia só, o último marcado, e o pedido em qualquer um dos dias vale a visita (começou
//   com a planilha do Power BI). Área pendente ou não atendida fica fora da conta;
// - o dia de faturamento, em que dia da semana a área fatura (a quinzenal, com uma data em que faturou). É dele que a
//   página Metas tira o ritmo dos vendedores da Bahia; só as áreas da Bahia mostram essa linha. Área sem dia de
//   faturamento segue pelos dias úteis.
// Os vendedores que cada pessoa acompanha na Gestão (e na API pública) são os do acesso dela, escolhidos em Usuários.
// Tudo vale depois de Salvar.
import { api, esc, fmt, icone, toast } from "./util.js";

const DIAS = [[1, "Seg"], [2, "Ter"], [3, "Qua"], [4, "Qui"], [5, "Sex"], [6, "Sáb"], [7, "Dom"]];
const DIAS_FAT = DIAS.slice(0, 6);  // faturamento: de segunda a sábado
const FILTROS_AREA = [
  { id: "pendentes", nome: "Pendentes" }, { id: "atendidas", nome: "Com dias" },
  { id: "nao", nome: "Não atendidas" }, { id: "semfat", nome: "Sem faturamento" }, { id: "todas", nome: "Todas" },
];

let raiz = null;
let dados = null;          // resposta de /api/gestao/config
let orig = null, rasc = null;
let buscaArea = "", filtroArea = "pendentes";
// As áreas mexidas desde a última troca de filtro ou busca: continuam na lista mesmo saindo do filtro (na lista
// Pendentes, a área sumia no primeiro clique e não dava para marcar o segundo dia).
let fixas = new Set();

const clone = (o) => JSON.parse(JSON.stringify(o));

export function configGestaoTemAlteracoes() { return !!(rasc && contarAlteracoes() > 0); }

export async function montarConfigGestao(container) {
  raiz = container;
  if (rasc && contarAlteracoes() > 0) { render(); return; }
  container.innerHTML = `<div class="config"><div class="esqueleto" style="height:300px"></div><div class="esqueleto" style="height:600px"></div></div>`;
  try {
    carregarDados(await api("/api/gestao/config"));
    render();
  } catch (e) {
    container.innerHTML = `<div class="cartao vazio">${icone("alerta")}<p>Não foi possível abrir a configuração: ${esc(e.message)}</p></div>`;
  }
}

function carregarDados(r) {
  dados = r;
  orig = {
    areas: Object.fromEntries((dados.areas || []).map((a) => [a.id, a.dias])),  // null = pendente; [] = não atendida
    // null = sem dia de faturamento; quinzenal: a data de referência (null = fatura toda semana)
    fat: Object.fromEntries((dados.areas || []).map((a) => [a.id, a.faturamento
      ? { dias: a.faturamento.dias, quinzenal: a.faturamento.quinzenal || null } : null])),
  };
  rasc = clone(orig);
  fixas = new Set();
}

// ---------- apoio ----------
const areaMudou = (id) => JSON.stringify(rasc.areas[id]) !== JSON.stringify(orig.areas[id]);
const fatMudou = (id) => JSON.stringify(rasc.fat[id]) !== JSON.stringify(orig.fat[id]);
const linhaMudou = (id) => areaMudou(id) || fatMudou(id);
const areasMudadas = () => Object.keys(rasc.areas).filter(areaMudou);
const fatMudadas = () => Object.keys(rasc.fat).filter(fatMudou);
const pendentes = () => (dados.areas || []).filter((a) => rasc.areas[a.id] == null && a.ativos > 0).length;
// O dia de faturamento só interessa nas áreas da Bahia (e em quem já tem um gravado, para dar para tirar)
const temFaturamento = (a) => a.bahia || orig.fat[a.id] != null;
// (com o ritmo pelos faturamentos desligado, o aviso das áreas sem dia de faturamento não aparece)
const semFaturamento = () => (dados.ritmo_por_faturamento === false ? 0
  : (dados.areas || []).filter((a) => a.bahia && a.ativos > 0 && rasc.fat[a.id] == null).length);
const nomesDias = (dias) => dias.map((d) => DIAS[d - 1][1]).join(", ");

function contarAlteracoes() { return new Set([...areasMudadas(), ...fatMudadas()]).size; }

// ---------- estrutura ----------
function render() {
  raiz.innerHTML = `
  <div class="config">
    <aside class="cartao config-menu entra" style="--i:0">
      <button data-secao="areas" class="ativa">${icone("calendario")}Dias das áreas<span class="cont">${pendentes()}</span></button>
      <div class="dica">${icone("info")} Cada pessoa vê as campanhas, os objetivos e o histórico dos vendedores do acesso dela,
        escolhidos em <a href="#/usuarios">Usuários</a>. Só os administradores lançam e mudam. Os dias de atendimento das
        áreas valem para a efetividade; o dia de faturamento, para o ritmo das Metas da Bahia.</div>
    </aside>
    <div id="cg-secao"></div>
  </div>
  <div class="barra-salvar" id="cg-barra">
    <span id="cg-n">Alterações não salvas</span>
    <button class="btn" id="cg-descartar">Descartar</button>
    <button class="btn primario" id="cg-salvar">${icone("disco")}Salvar alterações</button>
  </div>`;
  raiz.querySelector("#cg-salvar").addEventListener("click", salvar);
  raiz.querySelector("#cg-descartar").addEventListener("click", () => { rasc = clone(orig); fixas = new Set(); render(); });
  secaoAreas(raiz.querySelector("#cg-secao"));
  atualizarBarra();
}

const textoPendentes = (n) =>
  `${n} área${n === 1 ? "" : "s"} com clientes ativos ainda sem dia: os clientes delas ficam fora da efetividade.`;
const textoSemFaturamento = (n) =>
  `${n} área${n === 1 ? "" : "s"} da Bahia com clientes ativos sem dia de faturamento: no ritmo das Metas da Bahia ela${n === 1 ? " conta" : "s contam"} pelos dias úteis.`;

function atualizarBarra() {
  const n = contarAlteracoes();
  raiz.querySelector("#cg-barra").classList.toggle("visivel", n > 0);
  raiz.querySelector("#cg-n").textContent = n === 1 ? "1 alteração não salva" : `${n} alterações não salvas`;
  const p = pendentes();
  raiz.querySelector(".config-menu .cont").textContent = p;
  const aviso = raiz.querySelector("#ca-pendentes");
  if (aviso) { aviso.hidden = !p; aviso.querySelector("span").textContent = textoPendentes(p); }
  const f = semFaturamento();
  const avisoFat = raiz.querySelector("#ca-semfat");
  if (avisoFat) { avisoFat.hidden = !f; avisoFat.querySelector("span").textContent = textoSemFaturamento(f); }
}

// ======================================================================================
// Dias de atendimento e dia de faturamento das áreas comerciais
// ======================================================================================
function secaoAreas(alvo) {
  const n = pendentes(), f = semFaturamento();
  alvo.innerHTML = `
  <section class="cartao secao entra" style="--i:1">
    <div class="cartao-cab"><div><h2>${icone("calendario")}Dias de atendimento e de faturamento das áreas</h2>
      <p class="sub"><b>Atende:</b> os dias em que o vendedor pode atender a área (um ou mais). Na efetividade, a semana da
        área conta como um dia só, o último marcado: cada cliente ativo tem uma visita, que vale com o pedido em qualquer
        um dos dias. Área pendente ou não atendida fica fora da conta (pedidos e visitas).</p>
      <p class="sub"><b>Fatura:</b> o dia da semana em que a área fatura (só nas áreas da Bahia). É por ele que a página
        Metas conta o ritmo dos vendedores da Bahia: os faturamentos das áreas de cada um que já aconteceram, no lugar
        dos dias úteis. Na área que fatura a cada 15 dias, marque Quinzenal e informe uma data em que ela faturou. O
        faturamento que cairia num feriado conta no dia anterior.</p>
      ${dados.ritmo_por_faturamento === false ? `<p class="usu-nota aviso-nota">${icone("alerta")}<span>O ritmo pelos
        faturamentos está desligado por enquanto, em revisão: a página Metas conta o ritmo da Bahia pelos dias úteis.
        Os dias de faturamento marcados aqui continuam guardados.</span></p>` : ""}</div></div>
    ${dados.aviso_areas ? `<div class="aviso">${icone("alerta")}<span>${esc(dados.aviso_areas)}</span></div>` : ""}
    <p class="usu-nota aviso-nota" id="ca-pendentes"${n ? "" : " hidden"}>${icone("alerta")}<span>${textoPendentes(n)}</span></p>
    <p class="usu-nota aviso-nota" id="ca-semfat"${f ? "" : " hidden"}>${icone("alerta")}<span>${textoSemFaturamento(f)}</span></p>
    <div class="barra-ferramentas usu-busca">
      <label class="campo sem-seta"><span class="ic-campo">${icone("busca")}</span><input id="ca-busca" type="search" placeholder="Buscar área ou código" value="${esc(buscaArea)}"></label>
      <div class="seg-mini" role="group" aria-label="Quais áreas">${FILTROS_AREA.map((x) => `<button type="button" data-filtro="${x.id}" class="${filtroArea === x.id ? "ativo" : ""}">${x.nome}</button>`).join("")}</div>
      <button class="btn" type="button" id="ca-sugestoes" title="Nas áreas pendentes, marca o dia que o nome da área diz (ex.: “TEIXEIRA (SEXTA)”)">${icone("raio")}Usar o dia do nome nas pendentes</button>
      <button class="btn" type="button" id="ca-sugestoes-fat" title="Nas áreas da Bahia sem dia de faturamento, marca o dia da semana em que as notas das últimas 13 semanas saíram">${icone("raio")}Usar o dia das notas nas sem faturamento</button>
    </div>
    <div class="areas-lista" id="ca-lista"></div>
  </section>`;
  alvo.querySelector("#ca-busca").addEventListener("input", (e) => { buscaArea = e.target.value; fixas = new Set(); desenharAreas(); });
  alvo.querySelectorAll("[data-filtro]").forEach((b) => b.addEventListener("click", () => {
    filtroArea = b.dataset.filtro;
    fixas = new Set();
    alvo.querySelectorAll("[data-filtro]").forEach((x) => x.classList.toggle("ativo", x === b));
    desenharAreas();
  }));
  alvo.querySelector("#ca-sugestoes").addEventListener("click", () => {
    let k = 0;
    for (const a of dados.areas) {
      if (rasc.areas[a.id] == null && a.sugestao?.length) { rasc.areas[a.id] = [...a.sugestao]; fixas.add(a.id); k++; }
    }
    toast(k ? `${k} área${k === 1 ? "" : "s"} com o dia do nome (confira e salve)` : "Nenhuma pendente com o dia no nome", k ? "ok" : "erro");
    desenharAreas();
    atualizarBarra();
  });
  alvo.querySelector("#ca-sugestoes-fat").addEventListener("click", () => {
    let k = 0;
    for (const a of dados.areas) {
      if (a.bahia && rasc.fat[a.id] == null && a.faturamento_sugestao?.dias?.length) {
        rasc.fat[a.id] = { dias: [...a.faturamento_sugestao.dias], quinzenal: null };
        fixas.add(a.id);
        k++;
      }
    }
    toast(k ? `${k} área${k === 1 ? "" : "s"} com o dia das notas (confira, marque as quinzenais e salve)` : "Nenhuma área da Bahia sem faturamento com notas nas últimas semanas", k ? "ok" : "erro");
    desenharAreas();
    atualizarBarra();
  });
  const lista = alvo.querySelector("#ca-lista");
  lista.addEventListener("click", aoClicarArea);
  lista.addEventListener("change", aoMudarData);
  desenharAreas();
}

function estadoArea(a) {
  const d = rasc.areas[a.id];
  if (d == null) return "pendente";
  return d.length ? "atendida" : "nao";
}

// O que as notas das últimas semanas mostram: "Sex 92% · Seg 8%" (os dias com 5% ou mais do valor faturado)
function textoNotas(s) {
  const partes = Object.entries(s?.partes || {}).filter(([, p]) => p >= 0.05).sort((x, y) => y[1] - x[1]);
  return partes.map(([d, p]) => `${DIAS[d - 1][1]} ${fmt.pct(p, 0)}`).join(" · ");
}

function linhaFaturamento(a) {
  if (!temFaturamento(a)) return "";
  const f = rasc.fat[a.id];
  const dias = f?.dias || [];
  const sug = a.faturamento_sugestao;
  const notas = textoNotas(sug);
  const usar = !f && sug?.dias?.length
    ? `<button class="btn" type="button" data-fat-sugestao="${a.id}" title="O dia da semana em que as notas da área saíram nas últimas 13 semanas">Usar ${nomesDias(sug.dias)}</button>` : "";
  return `<div class="area-campo"><span class="rot">Fatura</span>
      <div class="dias-semana fat" role="group" aria-label="Dia de faturamento de ${esc(a.nome)}">${DIAS_FAT.map(([d, n]) =>
        `<button type="button" data-fat="${d}" aria-pressed="${dias.includes(d)}" class="${dias.includes(d) ? "ativo" : ""}">${n}</button>`).join("")}</div>
      <button type="button" class="quinz ${f?.quinzenal != null ? "ativo" : ""}" data-quinz="${a.id}" aria-pressed="${f?.quinzenal != null}"${f ? "" : " disabled"}
        title="A área fatura a cada 15 dias (semana sim, semana não)">Quinzenal</button>${usar}
    </div>
    ${f?.quinzenal != null ? `<div class="area-campo"><label class="area-ref">faturou em
      <input type="date" data-ref="${a.id}" value="${esc(f.quinzenal)}" aria-label="Uma data em que ${esc(a.nome)} faturou"></label>
      <small>dali em diante, de 14 em 14 dias</small></div>` : ""}
    ${notas ? `<div class="area-campo"><small class="area-obs">Notas das últimas 13 semanas: ${notas}${sug.ultima ? ` · última em ${esc(fmt.dataCurta(sug.ultima))}` : ""}</small></div>` : ""}`;
}

function desenharAreas() {
  const termo = buscaArea.trim().toLowerCase();
  const lista = (dados.areas || []).filter((a) => {
    if (fixas.has(a.id)) return true;
    const st = estadoArea(a);
    if (filtroArea === "pendentes" && st !== "pendente") return false;
    if (filtroArea === "atendidas" && st !== "atendida") return false;
    if (filtroArea === "nao" && st !== "nao") return false;
    if (filtroArea === "semfat" && !(a.bahia && rasc.fat[a.id] == null)) return false;
    return !termo || `${a.nome} ${a.id}`.toLowerCase().includes(termo);
  }).sort((x, y) => (y.ativos - x.ativos) || x.nome.localeCompare(y.nome));
  const el = raiz.querySelector("#ca-lista");
  if (!lista.length) {
    const vazio = { pendentes: "Nenhuma área pendente.", semfat: "Nenhuma área da Bahia sem dia de faturamento." }[filtroArea];
    el.innerHTML = `<p class="usu-nota">${icone("busca")}<span>${vazio && !termo ? vazio : "Nenhuma área com esse filtro."}</span></p>`;
    return;
  }
  el.innerHTML = lista.map((a) => {
    const dias = rasc.areas[a.id] || [];
    const st = estadoArea(a);
    const mudou = linhaMudou(a.id);
    const chip = { pendente: `<span class="chip-papel inativo">Pendente</span>`, nao: `<span class="chip-papel inativo">Não atendida</span>`,
                   atendida: `<span class="chip-papel">${dias.length} dia${dias.length === 1 ? "" : "s"}</span>` }[st];
    const sug = st === "pendente" && a.sugestao?.length
      ? `<button class="btn" type="button" data-sugestao="${a.id}">Usar ${nomesDias(a.sugestao)}</button>` : "";
    return `<div class="area-linha ${mudou ? "mudou" : ""}" data-id="${a.id}">
      <div class="n"><b>${esc(a.nome)}${mudou ? " <em>(alterada)</em>" : ""}</b>
        <small>código ${a.id} · ${fmt.num(a.ativos)} cliente${a.ativos === 1 ? "" : "s"} ativo${a.ativos === 1 ? "" : "s"}${a.vendedores?.length ? ` · ${esc(a.vendedores.join(", "))}` : ""}${a.atualizada_por_nome && !mudou ? ` · por ${esc(a.atualizada_por_nome)}` : ""}</small></div>
      <div class="area-dias">
        <div class="area-campo"><span class="rot">Atende</span>
          <div class="dias-semana" role="group" aria-label="Dias de atendimento de ${esc(a.nome)}">${DIAS.map(([d, n]) =>
            `<button type="button" data-dia="${d}" aria-pressed="${dias.includes(d)}" class="${dias.includes(d) ? "ativo" : ""}">${n}</button>`).join("")}</div></div>
        ${linhaFaturamento(a)}
      </div>
      <div class="area-acoes">${chip}${sug}
        <button class="btn icone" type="button" data-nao="${a.id}" title="Não atendida (fica fora da efetividade, sem aviso)" aria-label="Marcar ${esc(a.nome)} como não atendida">${icone("menos")}</button>
        <button class="btn icone" type="button" data-limpar="${a.id}" title="Voltar o atendimento a pendente" aria-label="Voltar ${esc(a.nome)} a pendente">${icone("restaurar")}</button></div>
    </div>`;
  }).join("");
}

function aoClicarArea(e) {
  const b = e.target.closest("button");
  const linha = e.target.closest(".area-linha");
  if (!b || !linha) return;
  const id = Number(linha.dataset.id);
  const a = dados.areas.find((x) => x.id === id);
  if (b.dataset.dia) {
    const d = Number(b.dataset.dia);
    const atual = new Set(rasc.areas[id] || []);
    atual.has(d) ? atual.delete(d) : atual.add(d);
    // Sem nenhum dia marcado, a área volta a como estava ao abrir, se lá também não tinha dias (pendente ou não
    // atendida); se tinha, fica pendente. "Não atendida" é o botão próprio.
    const antes = orig.areas[id];
    rasc.areas[id] = atual.size ? [...atual].sort((x, y) => x - y) : (antes && !antes.length ? [] : null);
  } else if (b.dataset.fat) {
    // Dia de faturamento: sem nenhum dia marcado, a área fica sem dia de faturamento (e deixa de ser quinzenal)
    const d = Number(b.dataset.fat);
    const atual = new Set(rasc.fat[id]?.dias || []);
    atual.has(d) ? atual.delete(d) : atual.add(d);
    rasc.fat[id] = atual.size ? { dias: [...atual].sort((x, y) => x - y), quinzenal: rasc.fat[id]?.quinzenal ?? null } : null;
  } else if (b.dataset.quinz) {
    // Quinzenal: a data de referência começa pela última nota da área num dos dias marcados ("" = falta informar)
    const f = rasc.fat[id];
    if (!f) return;
    f.quinzenal = f.quinzenal != null ? null : (orig.fat[id]?.quinzenal || a.faturamento_sugestao?.ultima || "");
  } else if (b.dataset.fatSugestao) rasc.fat[id] = { dias: [...a.faturamento_sugestao.dias], quinzenal: null };
  else if (b.dataset.sugestao) rasc.areas[id] = [...a.sugestao];
  else if (b.dataset.nao) rasc.areas[id] = [];
  else if (b.dataset.limpar) rasc.areas[id] = null;
  else return;
  fixas.add(id);
  desenharAreas();
  atualizarBarra();
}

function aoMudarData(e) {
  const campo = e.target.closest("input[data-ref]");
  if (!campo) return;
  const id = Number(campo.dataset.ref);
  if (!rasc.fat[id]) return;
  rasc.fat[id].quinzenal = campo.value || "";
  fixas.add(id);
  desenharAreas();
  atualizarBarra();
}

// ---------- gravação ----------
async function salvar() {
  const btn = raiz.querySelector("#cg-salvar");
  const semData = fatMudadas().map((id) => dados.areas.find((a) => String(a.id) === String(id))).find((a) => rasc.fat[a.id]?.quinzenal === "");
  if (semData) { toast(`Informe uma data em que a área ${semData.nome} faturou (ela está como quinzenal)`, "erro"); return; }
  const areas = Object.fromEntries(areasMudadas().map((id) => [id, rasc.areas[id]]));
  const faturamento = Object.fromEntries(fatMudadas().map((id) => [id, rasc.fat[id]]));
  btn.disabled = true;
  try {
    carregarDados(await api("/api/gestao/config", { json: { areas, faturamento } }));
    toast("Configuração da Gestão salva");
    render();
  } catch (e) {
    toast(e.message, "erro");
  } finally {
    btn.disabled = false;
  }
}
