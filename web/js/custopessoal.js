// Página Custo Pessoal (RH): o RH envia os extratos mensais da folha em PDF (um por empregador) e a página monta o custo
// de cada pessoa e de cada setor, no lugar da planilha preenchida à mão, com o Excel para baixar. A conta fica no
// servidor (bi/custo_pessoal.py); aqui é a apresentação. Duas visões para comparar: "Por setor" (os setores do Magis,
// com o total de cada empresa) e "Como a planilha" (as abas da planilha antiga). Quem está sem setor aparece no
// quadro "Sem setor", para escolher ali; os setores à parte e o pró-labore ficam fora do total geral.
import { api, esc, fmt, icone, toast, guardar, ler, irParaLogin, ligarTooltips } from "./util.js";

const VISOES = { setor: { titulo: "Por setor", icone: "pasta" }, grupo: { titulo: "Como a planilha", icone: "arquivo" } };
const CHAVE_VISAO = "mv-custo-visao";
// As colunas que a tabela mostra sempre; as outras verbas aparecem com "Mostrar todas as verbas".
const RESUMIDAS = ["salario", "gratificacao", "he50", "comissao", "total_verbas", "ferias", "terco", "decimo", "inss",
  "fgts", "multa", "total", "encargos_pct"];

let raiz = null, dados = null, competencia = null, visao = ler(CHAVE_VISAO, "setor"), todas = false, ocupado = false;
let expandida = false; // a tabela cobrindo a tela, numa camada no body (botão Expandir; Esc volta)
let animar = true; // a entrada animada só ao abrir a página ou trocar o mês; redesenhos (abrir setor, excluir) não piscam
let recente = null; // o que acabou de mudar e ganha uma transição curta: "abrir:<setor>", "excluir" ou "expandir"
let excluindo = null; // o extrato com a confirmação de exclusão aberta na própria linha (id)
let metodoAberto = false; // o quadro "Como é calculado" aberto (fica aberto quando a página é redesenhada)
const DICA_VERBAS = "Só muda as colunas à vista; os totais são os mesmos. Desmarcado: salário, gratificação/prêmio, horas extras 50% e comissão, mais a conta (total das verbas, provisões, INSS, FGTS, multa e total). Marcado: também salário-família, ajuda de custo, triênio, feriado, horas 100%/domingo, DSR, adicional noturno, insalubridade, periculosidade, outros proventos e, à parte, as férias e a rescisão pagas no mês.";
const abertos = new Set(); // os setores abertos (as pessoas à vista)

const r$ = (v) => (v == null || isNaN(v) ? "—" : fmt.moeda2(v));
const pct = (v) => (v == null || isNaN(v) ? "—" : fmt.pct(v, 1));
const mesExtenso = (c) => {
  if (!c) return "—";
  const [a, m] = c.split("-");
  return `${["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
    "novembro", "dezembro"][+m - 1]} de ${a}`;
};

export function montarCustoPessoal(container) {
  container.innerHTML = `<div class="cp" id="cp-raiz">
    <div class="controles entra" style="--i:0">
      <div class="proj-titulo"><span class="proj-icone">${icone("moeda")}</span>
        <div><b>Custo Pessoal</b><small id="cp-sub">Os extratos da folha viram o custo por setor</small></div></div>
      <div class="filtros">
        <label class="campo"><span class="ic-campo">${icone("calendario")}</span><select id="cp-comp" aria-label="Competência"></select></label>
        <div class="visoes" id="cp-visoes">${Object.entries(VISOES).map(([k, v]) =>
          `<button type="button" class="visao${k === visao ? " ativa" : ""}" data-visao="${k}">${icone(v.icone)}${v.titulo}</button>`).join("")}</div>
        <button type="button" class="btn" id="cp-excel">${icone("abaixo")}<span>Excel</span></button>
      </div>
    </div>
    <div id="cp-corpo"><div class="vazio">${icone("relogio")}<p>Carregando…</p></div></div>
    <input type="file" id="cp-arquivo-pdf" accept="application/pdf,.pdf" multiple hidden>
  </div>`;
  raiz = container.querySelector("#cp-raiz");
  raiz.querySelector("#cp-comp").addEventListener("change", (ev) => { animar = true; carregar(ev.target.value); });
  raiz.querySelector("#cp-visoes").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-visao]");
    if (!b || b.dataset.visao === visao) return;
    visao = b.dataset.visao;
    guardar(CHAVE_VISAO, visao);
    raiz.querySelectorAll("[data-visao]").forEach((x) => x.classList.toggle("ativa", x === b));
    abertos.clear();
    desenhar();
  });
  raiz.querySelector("#cp-excel").addEventListener("click", (ev) => exportar(ev.currentTarget));
  raiz.querySelector("#cp-arquivo-pdf").addEventListener("change", (ev) => enviarExtratos([...ev.target.files], ev.target));
  raiz.addEventListener("click", aoClicar);
  raiz.addEventListener("change", aoMudar);
  raiz.addEventListener("toggle", (ev) => { if (ev.target.matches?.(".metodo details")) metodoAberto = ev.target.open; }, true);
  document.removeEventListener("keydown", aoTeclar);
  document.addEventListener("keydown", aoTeclar);
  window.removeEventListener("hashchange", aoSair);
  window.addEventListener("hashchange", aoSair);
  expandida = false;
  animar = true;
  document.body.classList.remove("cp-sem-rolagem");
  document.getElementById("cp-camada")?.remove();
  carregar(competencia);
}

async function carregar(comp) {
  try {
    dados = await api(`/api/rh/custo${comp ? `?competencia=${encodeURIComponent(comp)}` : ""}`);
    competencia = dados.competencia;
  } catch (err) {
    raiz.querySelector("#cp-corpo").innerHTML = `<div class="aviso">${icone("alerta")}<div>${esc(err.message)}</div></div>`;
    return;
  }
  desenhar();
}

function desenhar() {
  const corpo = raiz.querySelector("#cp-corpo");
  const sel = raiz.querySelector("#cp-comp");
  if (!dados.ativo) {
    corpo.innerHTML = `<div class="aviso">${icone("info")}<div>${esc(dados.aviso)}</div></div>`;
    sel.innerHTML = "";
    return;
  }
  sel.innerHTML = dados.competencias.length
    ? dados.competencias.map((c) => `<option value="${esc(c)}"${c === dados.competencia ? " selected" : ""}>${esc(mesExtenso(c))}</option>`).join("")
    : `<option value="">Nenhum mês ainda</option>`;
  raiz.querySelector("#cp-excel").disabled = !dados.linhas.length;
  raiz.querySelector("#cp-sub").textContent = dados.competencia
    ? `${mesExtenso(dados.competencia)} · ${dados.extratos.length} extrato(s) · ${dados.total.pessoas} pessoa(s) no total`
    : "Os extratos da folha viram o custo por setor";
  corpo.innerHTML = [cartaoExtratos(), dados.linhas.length ? resumo() : "", cartaoPendentes(), expandida ? "" : tabela(),
    aParte(), cartaoAvisos(), metodo()].join("");
  corpo.classList.toggle("cp-quieto", !animar);
  animar = false;
  ligarTooltips(corpo);
  camada();
  recente = null;
}

// A tabela expandida fica numa camada no body, por cima do menu: dentro da página, que tem animação, o "fixed" ficaria
// preso a ela (e cortado pela lateral).
function camada() {
  let c = document.getElementById("cp-camada");
  if (!expandida) { c?.remove(); return; }
  if (!c) {
    c = document.createElement("div");
    c.id = "cp-camada";
    c.className = "cp-camada cp-quieto";
    c.addEventListener("click", aoClicar);
    c.addEventListener("change", aoMudar);
    document.body.appendChild(c);
  }
  c.innerHTML = tabela();
  ligarTooltips(c);
}

// ---------------------------------------------------------------- os quadros

function cartaoExtratos() {
  const lista = dados.extratos.map((e) => String(e.id) === String(excluindo)
    ? `<li class="cp-confirmar${recente === "excluir" ? " cp-novo" : ""}" role="alertdialog" aria-label="Confirmar a exclusão">${icone("alerta")}
      <span><b>Excluir o extrato de ${esc(e.unidade)} de ${esc(mesExtenso(dados.competencia))}?</b>
      Os totais do mês ficam sem essa empresa até ela ser enviada de novo. O setor das pessoas continua guardado.</span>
      <button type="button" class="btn" data-cancelar-exclusao>Cancelar</button>
      <button type="button" class="btn cp-btn-excluir" data-confirmar-exclusao="${e.id}">${icone("lixeira")}<span>Excluir</span></button></li>`
    : `<li><b>${esc(e.unidade)}</b><span>${e.pessoas} pessoa(s) · enviado
    ${esc(fmt.dataCurta((e.enviado_em || "").slice(0, 10)))} às ${esc((e.enviado_em || "").slice(11, 16))} por ${esc(e.enviado_por)}</span>
    <button type="button" class="btn icone perigo" data-excluir="${e.id}" title="Excluir este extrato" aria-label="Excluir o extrato de ${esc(e.unidade)}">${icone("lixeira")}</button></li>`).join("");
  return `<section class="cartao secao entra" style="--i:1">
    <div class="cartao-cab"><div><h3>${icone("arquivo")}Extratos do mês</h3>
      <p class="sub">O "Extrato Mensal" da contabilidade, um PDF por empresa (matriz, filial, Transportadora e Fazenda). O mês
      sai do próprio PDF; mandar de novo o da mesma empresa troca o anterior.</p></div>
      <button type="button" class="btn primario" id="cp-enviar"${ocupado ? " disabled" : ""}>${icone("mais")}<span>Enviar extratos</span></button></div>
    ${(dados.faltando || []).map((u) => `<div class="aviso cp-faltando">${icone("alerta")}<div><b>Extrato de ${esc(u)} faltando.</b>
      Os totais deste mês estão sem essa empresa.</div></div>`).join("")}
    ${lista ? `<ul class="cp-extratos">${lista}</ul>` : `<div class="vazio">${icone("arquivo")}<p>Nenhum extrato enviado ainda.</p></div>`}
  </section>`;
}

function resumo() {
  const t = dados.total;
  const kpi = (rotulo, valor, sub, ic) => `<div class="cartao kpi"><div class="kpi-cab"><span class="kpi-rotulo">${icone(ic)}${rotulo}</span></div>
    <div class="cp-kpi-valor">${valor}</div><small class="cp-kpi-sub">${sub}</small></div>`;
  return `<div class="kpis n4 secao entra" style="--i:2">
    ${kpi("Custo total", r$(t.total), "verbas, provisões e encargos, sem os itens à parte", "moeda")}
    ${kpi("Verbas da folha", r$(t.total_verbas), "salário, adicionais, horas e comissão", "recibo")}
    ${kpi("Provisões e encargos", r$(t.total - t.total_verbas), `${pct(t.encargos_pct)} do custo total`, "grafico")}
    ${kpi("Pessoas", fmt.num(t.pessoas, 0), `custo médio ${r$(t.pessoas ? t.total / t.pessoas : 0)}`, "pessoas")}
  </div>`;
}

const opcoes = (lista, atual) => `<option value="">Escolha…</option>${lista.map((s) =>
  `<option${s === atual ? " selected" : ""}>${esc(s)}</option>`).join("")}<option value="__novo">Outro (digitar)…</option>`;

function cartaoPendentes() {
  const p = dados.pendentes || [];
  if (!p.length) return "";
  const campo = visao === "grupo" ? "grupo" : "setor";
  const lista = campo === "grupo" ? dados.grupos : dados.setores;
  const faltam = p.filter((x) => !x[campo]);
  if (!faltam.length) return "";
  return `<section class="cartao secao entra cp-pendentes" style="--i:3">
    <div class="cartao-cab"><div><h3>${icone("alerta")}Sem ${campo === "grupo" ? "aba da planilha" : "setor"} (${faltam.length})</h3>
      <p class="sub">Pessoas dos extratos que ainda não têm ${campo === "grupo" ? "a aba da planilha" : "setor"}: admissões novas,
      ou quem ainda não tem ${campo === "grupo" ? "aba" : "setor"} cadastrado. Escolha e grave; a escolha vale para os próximos meses (pelo CPF).</p></div>
      <button type="button" class="btn primario" data-gravar-pendentes="${campo}">${icone("disco")}<span>Gravar</span></button></div>
    <div class="tabela-rolagem"><table class="dados cp-tab-pend"><thead><tr><th>Pessoa</th><th>Função</th><th>Empresa</th><th>${campo === "grupo" ? "Aba da planilha" : "Setor"}</th></tr></thead>
    <tbody>${faltam.map((x) => `<tr data-cpf="${esc(x.cpf)}" data-nome="${esc(x.nome)}"><td>${esc(x.nome)}</td><td>${esc(x.cargo)}</td><td>${esc(x.unidade)}</td>
      <td><select class="cp-sel" data-campo="${campo}">${opcoes(lista, "")}</select></td></tr>`).join("")}</tbody></table></div>
  </section>`;
}

function colunas() {
  const todasCols = [...dados.colunas, ...dados.conta.filter((c) => c.id !== "fora")];
  const cols = todas ? todasCols : todasCols.filter((c) => RESUMIDAS.includes(c.id));
  return todas ? [...cols, dados.conta.find((c) => c.id === "fora")] : cols;
}

const celula = (c, v) => `<td class="${c.id === "total" ? "cp-total" : ""}${c.id === "fora" ? " cp-fora" : ""}">${c.id === "encargos_pct" ? pct(v) : r$(v)}</td>`;

function linhaGrupo(nome, t, chave, nivel, cols) {
  const aberto = abertos.has(chave);
  return `<tr class="cp-grupo n${nivel}${aberto ? " aberto" : ""}${recente === `abrir:${chave}` ? " cp-girou" : ""}" data-abrir="${esc(chave)}">
    <td><span class="cp-seta">${icone("seta")}</span>${esc(nome)} <small>${t.pessoas} pessoa(s)</small></td>
    ${cols.map((c) => celula(c, t[c.id])).join("")}</tr>`;
}

function linhasPessoas(lista, chave, cols) {
  if (!abertos.has(chave)) return "";
  const novo = recente === `abrir:${chave}`;
  return lista.map((x, i) => `<tr class="cp-pessoa${novo ? " cp-novo" : ""}"${novo ? ` style="--i:${Math.min(i, 12)}"` : ""}><td><b>${esc(x.nome)}</b><small>${esc(x.cargo)}${x.situacao && x.situacao !== "Trabalhando" ? ` · ${esc(x.situacao)}` : ""}</small></td>
    ${cols.map((c) => celula(c, x[c.id])).join("")}</tr>`).join("");
}

function tabela() {
  if (!dados.linhas.length) return "";
  const cols = colunas();
  const contam = dados.linhas.filter((x) => !x.a_parte);
  let corpo = "";
  if (visao === "grupo") {
    const nomes = [...new Set(contam.map((x) => x.grupo))].sort(ordem);
    for (const g of nomes) {
      const l = contam.filter((x) => x.grupo === g);
      corpo += linhaGrupo(g, somar(l), `g:${g}`, 1, cols) + linhasPessoas(l, `g:${g}`, cols);
    }
  } else {
    const unidades = [...new Set(contam.map((x) => x.unidade))].sort();
    for (const u of unidades) {
      const da = contam.filter((x) => x.unidade === u);
      corpo += `<tr class="cp-unidade"><td>${icone("loja")}${esc(u)} <small>${da.length} pessoa(s)</small></td>${cols.map((c) => celula(c, somar(da)[c.id])).join("")}</tr>`;
      for (const s of [...new Set(da.map((x) => x.setor))].sort(ordem)) {
        const l = da.filter((x) => x.setor === s);
        corpo += linhaGrupo(s, somar(l), `s:${u}:${s}`, 2, cols) + linhasPessoas(l, `s:${u}:${s}`, cols);
      }
    }
  }
  return `<section class="cartao ${expandida ? `cp-expandida${recente === "expandir" ? " cp-novo" : ""}` : "secao entra"}" style="--i:4">
    <div class="cartao-cab"><div><h3>${icone(VISOES[visao].icone)}${visao === "grupo" ? "Como a planilha" : "Por setor"}</h3>
      <p class="sub">${visao === "grupo" ? "Pelas abas da planilha antiga de custo pessoal." : "Pelos setores do Magis, com o total de cada empresa."}
      Clique num setor para ver as pessoas. Provisões (férias, 1/3 e 13º) como na planilha; INSS e FGTS do extrato.</p></div>
      <div class="cp-acoes"><label class="cp-check"><input type="checkbox" id="cp-todas"${todas ? " checked" : ""}> Mostrar todas as verbas</label>
      <span class="cp-info" tabindex="0" role="note" aria-label="${esc(DICA_VERBAS)}" data-tt="${esc(DICA_VERBAS)}">${icone("info")}</span>
      <button type="button" class="btn" data-expandir title="${expandida ? "Voltar ao tamanho normal (Esc)" : "Ver a tabela na tela inteira"}">${icone(expandida ? "recolher" : "expandir")}<span>${expandida ? "Recolher" : "Expandir"}</span></button></div></div>
    <div class="tabela-rolagem cp-rolagem"><table class="dados cp-tab"><thead><tr><th>${visao === "grupo" ? "Aba / pessoa" : "Empresa / setor / pessoa"}</th>
      ${cols.map((c) => `<th>${esc(c.titulo)}</th>`).join("")}</tr></thead>
      <tbody>${corpo}</tbody>
      <tfoot><tr><td>Total geral</td>${cols.map((c) => celula(c, dados.total[c.id])).join("")}</tr></tfoot></table></div>
  </section>`;
}

function aParte() {
  const a = dados.a_parte || [], p = dados.pro_labore || [];
  if (!a.length && !p.length) return "";
  const cols = colunas();
  return `<section class="cartao secao entra" style="--i:5">
    <div class="cartao-cab"><div><h3>${icone("info")}À parte (fora do total geral)</h3>
      <p class="sub">Os funcionários do Mauro Sergio e o pró-labore aparecem aqui e não entram no total.</p></div></div>
    ${a.length ? `<div class="tabela-rolagem"><table class="dados cp-tab"><thead><tr><th>Pessoa</th>${cols.map((c) => `<th>${esc(c.titulo)}</th>`).join("")}</tr></thead>
      <tbody>${a.map((x) => `<tr class="cp-pessoa"><td><b>${esc(x.nome)}</b><small>${esc(x.setor)} · ${esc(x.cargo)}</small></td>${cols.map((c) => celula(c, x[c.id])).join("")}</tr>`).join("")}</tbody>
      <tfoot><tr><td>Total à parte</td>${cols.map((c) => celula(c, somar(a)[c.id])).join("")}</tr></tfoot></table></div>` : ""}
    ${p.length ? `<table class="dados cp-prolabore"><thead><tr><th>Pró-labore</th><th>Empresa</th><th>Valor</th><th>INSS da empresa (20%)</th></tr></thead>
      <tbody>${p.map((x) => `<tr><td>${esc(x.nome)}</td><td>${esc(x.unidade)}</td><td>${r$(x.valor)}</td><td>${r$(x.inss)}</td></tr>`).join("")}</tbody></table>` : ""}
  </section>`;
}

function cartaoAvisos() {
  if (!dados.avisos?.length) return "";
  return `<div class="aviso secao">${icone("alerta")}<div><b>Para conferir</b><ul>${dados.avisos.map((a) => `<li>${esc(a)}</li>`).join("")}</ul></div></div>`;
}



function metodo() {
  return `<section class="cartao secao entra metodo" style="--i:7">
    <details${metodoAberto ? " open" : ""}>
      <summary>
        <h3>${icone("info")}Como é calculado</h3>
        <span class="sub">De onde vem cada coluna, as provisões, os encargos e o que fica de fora ou à parte</span>
      </summary>
      <div class="metodo-corpo">
        <p>Tudo sai dos extratos mensais da folha que a contabilidade gera (o "Extrato Mensal", um PDF por empresa). O extrato
          não traz o setor: ele vem do cadastro da pessoa, pelo CPF.</p>
        <ol class="metodo-passos">
          <li><b>Verbas:</b> os proventos de cada pessoa no extrato, pelo código do evento, e cada verba sempre na mesma
            coluna em todos os setores (na planilha antiga, a mesma coluna mudava de sentido conforme a aba). Insalubridade
            e periculosidade têm coluna própria. Um provento de código novo entra em "Outros proventos", com aviso.</li>
          <li><b>Dias afastados:</b> os dias de afastamento que o extrato paga e desconta de volta (desconto 8801) saem do
            salário: o custo deles é zero. Os primeiros 15 dias de afastamento por acidente, pagos pela empresa, contam.</li>
          <li><b>Provisões, como na planilha:</b> a base é o total das verbas sem o salário-família e a ajuda de custo.
            Férias = base ÷ 12; 1/3 de férias = férias ÷ 3; 13º = base ÷ 12.</li>
          <li><b>INSS da empresa:</b> a taxa real de cada extrato (parte da empresa, RAT e terceiros, sobre a base total do
            extrato sem o pró-labore) aplicada à base das provisões. Em novembro de 2026: Laticínio 26,7%, filial ES 28,8%,
            Transportadora 27,3% e Fazenda 2,7% (só terceiros). A planilha antiga usava 26,2% fixo (5,7% na Fazenda).</li>
          <li><b>FGTS:</b> a taxa de cada pessoa no extrato (8%, ou 2% no aprendiz) sobre a mesma base. No mês da rescisão,
            8%: o FGTS do extrato traz o rescisório junto. <b>Multa rescisória:</b> provisão de 40% do FGTS.</li>
          <li><b>Total folha</b> = verbas + férias + 1/3 + 13º + INSS + FGTS + multa. <b>% encargos</b> = (total − verbas) ÷
            total.</li>
          <li><b>Fora do custo:</b> as férias e a rescisão pagas no mês (já entram pela provisão), mostradas na coluna
            "Férias e rescisão pagas" quando todas as verbas estão à vista; os descontos (INSS do empregado, vales,
            convênios, empréstimos e as faltas: a falta é descontada do que a pessoa recebe, mas o salário do custo
            continua o cheio, como na planilha do RH); as despesas e horas extras "por fora" que a planilha antiga trazia no rodapé.</li>
          <li><b>À parte, fora do total geral:</b> os funcionários do Mauro Sergio, na folha da Fazenda, e o pró-labore
            (com o INSS de 20% que a empresa paga sobre ele).</li>
          <li><b>Visões:</b> "Por setor" agrupa pelos setores do cadastro, com o total de cada empresa; "Como a planilha",
            pelas abas da planilha antiga. Quem não tem setor ou aba aparece no quadro do alto para escolher.</li>
          <li><b>Extratos:</b> o mês sai do próprio PDF. Mandar de novo o extrato da mesma empresa e mês troca o anterior;
            excluir um extrato não apaga o setor das pessoas (ele fica guardado pelo CPF).</li>
        </ol>
      </div>
    </details>
  </section>`;
}

// ---------------------------------------------------------------- contas e eventos

const ordem = (a, b) => (a === "Sem setor") - (b === "Sem setor") || a.localeCompare(b, "pt-BR");

function somar(lista) {
  const t = { pessoas: lista.length };
  for (const c of [...dados.colunas, ...dados.conta]) t[c.id] = lista.reduce((s, x) => s + (x[c.id] || 0), 0);
  t.encargos_pct = t.total ? (t.total - t.total_verbas) / t.total : 0;
  return t;
}

function aoClicar(ev) {
  if (ev.target.closest("[data-expandir]")) { expandir(!expandida); return; }
  const alvo = ev.target.closest("[data-abrir],#cp-enviar,[data-excluir],[data-cancelar-exclusao],[data-confirmar-exclusao],[data-gravar-pendentes]");
  if (!alvo) return;
  if (alvo.dataset.abrir) {
    const k = alvo.dataset.abrir;
    if (abertos.has(k)) abertos.delete(k);
    else { abertos.add(k); recente = `abrir:${k}`; }
    desenhar();
  } else if (alvo.id === "cp-enviar") {
    raiz.querySelector("#cp-arquivo-pdf").click();
  } else if (alvo.dataset.excluir) {
    excluindo = alvo.dataset.excluir;
    recente = "excluir";
    desenhar();
    raiz.querySelector("[data-cancelar-exclusao]")?.focus();
  } else if (alvo.hasAttribute("data-cancelar-exclusao")) {
    excluindo = null;
    desenhar();
  } else if (alvo.dataset.confirmarExclusao) {
    excluir(alvo.dataset.confirmarExclusao, alvo);
  } else if (alvo.dataset.gravarPendentes) {
    gravar(alvo.closest("section"), alvo.dataset.gravarPendentes, alvo);
  }
}

function expandir(sim) {
  expandida = sim;
  if (sim) recente = "expandir";
  document.body.classList.toggle("cp-sem-rolagem", sim);
  desenhar();
}

function aoTeclar(ev) {
  if (ev.key !== "Escape" || !raiz?.isConnected) return;
  if (expandida) expandir(false);
  else if (excluindo != null) { excluindo = null; desenhar(); }
}

// Saindo da página com a tabela expandida: a rolagem da tela volta (a página guarda o estado para a volta).
function aoSair() {
  if (!location.hash.startsWith("#/custo_pessoal")) {
    document.body.classList.remove("cp-sem-rolagem");
    document.getElementById("cp-camada")?.remove();
  } else if (expandida) {
    document.body.classList.add("cp-sem-rolagem");
    camada();
  }
}

function aoMudar(ev) {
  if (ev.target.id === "cp-todas") {
    todas = ev.target.checked;
    desenhar();
    return;
  }
  const sel = ev.target.closest(".cp-sel");
  if (sel && sel.value === "__novo") {
    const novo = (prompt("Nome do setor novo:") || "").trim();
    if (!novo) { sel.value = ""; return; }
    sel.insertAdjacentHTML("beforeend", `<option>${esc(novo)}</option>`);
    sel.value = novo;
  }
}

async function gravar(caixa, campo, botao) {
  const itens = [...caixa.querySelectorAll("tr[data-cpf]")].map((tr) => {
    const v = tr.querySelector(".cp-sel").value;
    return v && v !== "__novo" && v !== (tr.dataset.atual || "") ? { cpf: tr.dataset.cpf, nome: tr.dataset.nome, [campo]: v } : null;
  }).filter(Boolean);
  if (!itens.length) { toast("Nada mudou para gravar.", "aviso"); return; }
  botao.disabled = true;
  try {
    const r = await api("/api/rh/custo/cadastro", { json: { itens } });
    toast(`${r.gravados} pessoa(s) gravada(s).`);
    await carregar(competencia);
  } catch (err) {
    toast(`Não gravou: ${err.message}`, "erro");
    botao.disabled = false;
  }
}

async function enviarExtratos(arquivos, input) {
  if (!arquivos.length) return;
  ocupado = true;
  desenhar();
  let ultimo = null;
  excluindo = null;
  for (const a of arquivos) {
    if (a.size > 10 * 1024 * 1024) { toast(`${a.name}: passou de 10 MB.`, "erro"); continue; }
    toast(`Lendo ${a.name}…`);
    try {
      const r = await api("/api/rh/custo/extrato", { method: "POST", headers: { "Content-Type": "application/pdf" }, body: a });
      ultimo = r.competencia;
      toast(`${r.unidade} · ${mesExtenso(r.competencia)}: ${r.pessoas} pessoa(s)${r.substituiu ? " (trocou o anterior)" : ""}.`);
      if (r.avisos?.length) toast(`${a.name}: ${r.avisos.length} aviso(s) para conferir.`, "aviso");
    } catch (err) {
      toast(`${a.name}: ${err.message}`, "erro");
    }
  }
  input.value = "";
  ocupado = false;
  await carregar(ultimo || competencia);
}


async function excluir(id, botao) {
  const e = dados.extratos.find((x) => String(x.id) === String(id));
  botao.disabled = true;
  try {
    await api("/api/rh/custo/extrato/excluir", { json: { id: +id } });
    excluindo = null;
    toast(`Extrato de ${e?.unidade || "a empresa"} excluído.`);
    await carregar(dados.extratos.length > 1 ? competencia : null);  // sem nenhum extrato, o mês sai da lista
  } catch (err) {
    toast(`Não excluiu: ${err.message}`, "erro");
    botao.disabled = false;
  }
}

async function exportar(botao) {
  if (!dados?.linhas?.length) return;
  botao.disabled = true;
  try {
    const r = await fetch("/api/rh/custo/exportar", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ competencia: dados.competencia, visao }) });
    if (r.status === 401) { irParaLogin(); return; }
    if (!r.ok) {
      let msg = `erro ${r.status}`;
      try { msg = (await r.json()).erro || msg; } catch { /* sem corpo */ }
      throw new Error(msg);
    }
    const nome = /filename\*=UTF-8''([^;]+)/.exec(r.headers.get("Content-Disposition") || "");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await r.blob());
    link.download = nome ? decodeURIComponent(nome[1]) : "Custo pessoal.xlsx";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    toast("Arquivo salvo em Downloads.");
  } catch (err) {
    toast(`Não foi possível baixar o Excel: ${err.message}`, "erro");
  } finally {
    botao.disabled = false;
  }
}
