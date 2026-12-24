// Inicialização: sessão, tema, barra lateral, rotas, estado dos dados e atualização da cópia do banco.
// Cada pessoa vê só as páginas liberadas no cadastro dela. Cada página tem a sua configuração (botão
// Configurar dentro dela, só para administradores); Usuários fica na barra lateral. O servidor também barra.
import { api, esc, fmt, icone, irParaLogin, ligarTema, preencherIcones, toast } from "./util.js";
import { montarMetas, recarregarMetas } from "./metas.js";
import { montarProjecoes, recarregarProjecoes } from "./projecoes.js";
import { montarCredito, recarregarCredito, textoSubtitulo as subtituloCredito } from "./credito.js";
import { montarConfigCredito, configCreditoTemAlteracoes } from "./configcredito.js";
import { montarCapaCredito, capaTemAlteracoes } from "./capacredito.js";
import { montarAvalista, avalistaTemAlteracoes } from "./avalista.js";
import { montarConfig, configTemAlteracoes } from "./config.js";
import { montarConfigProjecoes, configProjecoesTemAlteracoes } from "./configprojecoes.js";
import { montarSugestao, recarregarSugestao, sugestaoTemAlteracoes } from "./sugestao.js";
import { montarConfigSugestao, configSugestaoTemAlteracoes } from "./configsugestao.js";
import { montarPremiacoes, recarregarPremiacoes } from "./premiacoes.js";
import { montarConfigPremiacoes, configPremiacoesTemAlteracoes } from "./configpremiacoes.js";
import { montarDevolucoes, recarregarDevolucoes } from "./devolucoes.js";
import { montarAssistente } from "./assistente.js";
import { montarConfigAssistente, configAssistenteTemAlteracoes } from "./configassistente.js";
import { montarGestao, recarregarGestao, gestaoTemAlteracoes } from "./gestao.js";
import { montarConfigGestao, configGestaoTemAlteracoes } from "./configgestao.js";
import { montarManejo, recarregarManejo } from "./manejo.js";
import { montarConfigManejo, configManejoTemAlteracoes } from "./configmanejo.js";
import { montarCrm, recarregarCrm } from "./crm.js";
import { montarConfigCrm, configCrmTemAlteracoes } from "./configcrm.js";
import { montarInadimplencia, recarregarInadimplencia } from "./inadimplencia.js";
import { montarRh, rhTemAlteracoes } from "./rh.js";
import { montarCustoPessoal } from "./custopessoal.js";
import { montarSincronizacao } from "./sincronizacao.js";
import { montarUsuarios, usuariosTemAlteracoes } from "./usuarios.js";
import { ligarMenuUsuario, mostrarUsuario } from "./conta.js";
import { aplicarOrdem, ligarLateral, marcarPagina, montarPastas, mostrarPaginas, primeiraPagina } from "./lateral.js";
import { ligarAvisos } from "./avisos.js";

const app = { opcoes: null, estado: null, rota: null, montadas: new Set(), remontar: new Set(), usuario: null, dados: {} };
const PAGINAS_DE_DADOS = ["metas", "projecoes", "sugestao", "premiacoes", "devolucoes", "gestao", "credito", "manejo", "crm",
  "inadimplencia"];

const ehAdmin = () => app.usuario?.papel === "admin";
// A Gestão muda com o setor da pessoa: no RH, a agenda e os prazos (rh.js); no Comercial, a equipe (gestao.js). O
// administrador vê a do Comercial na Gestão e a do RH na pasta RH do menu.
const gestaoRh = () => !ehAdmin() && app.usuario?.setor === "rh";

// Para criar uma página: acrescente aqui, no index.html (seção e item da lateral, dentro de #lateral-paginas) e, se
// ela for liberada por usuário, em PAGINAS de bi/acesso.py. A configuração de uma página é outra entrada, com `pai`:
// ela mantém a página de origem marcada na lateral e ganha o link de volta no topo.
const PAGINAS = {
  metas: {
    nome: "Metas",
    titulo: "Acompanhamento de Metas",
    montar: (el) => montarMetas(el, { opcoes: app.opcoes, admin: ehAdmin(), subtitulo: (d) => subtitulo("metas", d) }),
    recarregar: recarregarMetas,
  },
  projecoes: {
    nome: "Projeções",
    titulo: "Projeções de faturamento",
    montar: (el) => montarProjecoes(el, { admin: ehAdmin(), subtitulo: (d) => subtitulo("projecoes", d) }),
    recarregar: recarregarProjecoes,
  },
  configuracoes: {
    titulo: "Configurações das metas",
    fixo: "Produtos, vendedores, devoluções e dias úteis usados nos cálculos, e as abas que cada pessoa vê",
    pai: "metas",
    admin: true,
    sempreMonta: true,
    pendente: configTemAlteracoes,
    montar: (el) => montarConfig(el, { aoSalvar: () => PAGINAS_DE_DADOS.forEach((p) => app.remontar.add(p)) }),
  },
  "config-projecoes": {
    titulo: "Configurações das projeções",
    fixo: "Vendedores que entram na página",
    pai: "projecoes",
    admin: true,
    sempreMonta: true,
    pendente: configProjecoesTemAlteracoes,
    montar: (el) => montarConfigProjecoes(el, { aoSalvar: () => app.remontar.add("projecoes") }),
  },
  sugestao: {
    nome: "Sugestão de Metas",
    titulo: "Sugestão de metas",
    pendente: sugestaoTemAlteracoes,
    // Ajustar a meta de volume de quem tem a meta aprovada muda o painel de Metas: as outras páginas de dados remontam.
    montar: (el) => montarSugestao(el, {
      admin: ehAdmin(), subtitulo: (d) => subtitulo("sugestao", d),
      aoAjustar: (aprovadas) => { if (aprovadas) PAGINAS_DE_DADOS.filter((p) => p !== "sugestao").forEach((p) => app.remontar.add(p)); },
    }),
    recarregar: recarregarSugestao,
  },
  "config-sugestao": {
    titulo: "Configurações da sugestão de metas",
    fixo: "Regras da conta, faturamentos das áreas do BA e aprovação das metas",
    pai: "sugestao",
    admin: true,
    sempreMonta: true,
    pendente: configSugestaoTemAlteracoes,
    // Aprovar metas muda o painel de Metas (e os meses do filtro): as páginas de dados remontam com as opções novas.
    montar: (el) => montarConfigSugestao(el, {
      aoSalvar: async (metas) => {
        if (!metas) { app.remontar.add("sugestao"); return; }
        try { app.opcoes = await api("/api/opcoes"); } catch { /* fica com as opções de antes */ }
        PAGINAS_DE_DADOS.forEach((p) => app.remontar.add(p));
      },
    }),
  },
  premiacoes: {
    nome: "Premiações",
    titulo: "Premiações",
    montar: (el) => montarPremiacoes(el, { admin: ehAdmin(), subtitulo: (d) => subtitulo("premiacoes", d) }),
    recarregar: recarregarPremiacoes,
  },
  "config-premiacoes": {
    titulo: "Configurações das premiações",
    fixo: "Faixas dos vendedores, regras e metas dos supervisores, brindes da comissão e o acesso de cada pessoa",
    pai: "premiacoes",
    admin: true,
    sempreMonta: true,
    pendente: configPremiacoesTemAlteracoes,
    montar: (el) => montarConfigPremiacoes(el, { aoSalvar: () => app.remontar.add("premiacoes") }),
  },
  devolucoes: {
    nome: "Devoluções",
    titulo: "Devoluções",
    montar: (el) => montarDevolucoes(el, { admin: ehAdmin(), subtitulo: (d) => subtitulo("devolucoes", d) }),
    recarregar: recarregarDevolucoes,
  },
  assistente: {
    nome: "Assistente",
    titulo: "Assistente de dados",
    montar: (el) => montarAssistente(el, { admin: ehAdmin(), subtitulo: (d) => subtitulo("assistente", d) }),
  },
  "config-assistente": {
    titulo: "Configurações do assistente",
    fixo: "Quanto o assistente foi usado e os limites de cada pessoa",
    pai: "assistente",
    admin: true,
    sempreMonta: true,
    pendente: configAssistenteTemAlteracoes,
    montar: (el) => montarConfigAssistente(el, { aoSalvar: () => app.remontar.add("assistente") }),
  },
  gestao: {
    nome: "Gestão",
    get titulo() { return gestaoRh() ? "Gestão do RH" : "Gestão da equipe"; },
    get fixo() { return gestaoRh() ? "Sua agenda do mês, as tarefas e os prazos das entregas" : undefined; },
    pendente: () => (gestaoRh() ? rhTemAlteracoes() : gestaoTemAlteracoes()),
    montar: (el) => (gestaoRh() ? montarRh(el, { rota: "gestao" }) : montarGestao(el, {
      admin: ehAdmin(), eu: app.usuario, assistente: paginasPermitidas().includes("assistente"),
      subtitulo: (d) => subtitulo("gestao", d),
    })),
    get recarregar() { return gestaoRh() ? undefined : recarregarGestao; },
  },
  "config-gestao": {
    titulo: "Configurações da gestão",
    fixo: "Os dias de atendimento das áreas",
    pai: "gestao",
    admin: true,
    sempreMonta: true,
    pendente: configGestaoTemAlteracoes,
    montar: (el) => montarConfigGestao(el),
  },
  credito: {
    nome: "Crédito",
    titulo: "Reavaliação de Crédito",
    montar: (el) => montarCredito(el, { admin: ehAdmin(), subtitulo: (d) => subtitulo("credito", d) }),
    recarregar: recarregarCredito,
  },
  "config-credito": {
    titulo: "Configurações do crédito",
    fixo: "Prazo mínimo entre reanálises e validade dos dados do Serasa",
    pai: "credito",
    admin: true,
    sempreMonta: true,
    pendente: configCreditoTemAlteracoes,
    montar: (el) => montarConfigCredito(el, { aoSalvar: () => app.remontar.add("credito") }),
  },
  // Para quem tem a página de crédito (não só o administrador): a capa de análise de crédito, de um cadastro novo ou de
  // uma reanálise (#/credito-capa?c=12 abre a reanálise do cliente 12).
  "credito-capa": {
    titulo: "Capa de análise de crédito",
    fixo: "Cadastro novo ou reanálise, com a indicação de prazo e limite",
    pai: "credito",
    sempreMonta: true,
    pendente: capaTemAlteracoes,
    // remontarCredito: a página de crédito lê o cliente do link (#/credito?c=…) só quando monta
    montar: (el) => montarCapaCredito(el, { admin: ehAdmin(), remontarCredito: () => app.remontar.add("credito") }),
  },
  // Também para quem tem a página de crédito: o contrato de avalista (o cliente compra num CNPJ que não está no nome
  // dele e outra empresa ou pessoa garante), preenchido aqui e baixado em PDF igual ao modelo em Word.
  "credito-avalista": {
    titulo: "Contrato de avalista",
    fixo: "Para quando o cliente compra num CNPJ que não está no nome dele: preencha, guarde e baixe o PDF",
    pai: "credito",
    sempreMonta: true,
    pendente: avalistaTemAlteracoes,
    montar: (el) => montarAvalista(el, { admin: ehAdmin() }),
  },
  manejo: {
    nome: "Manejo da Base",
    titulo: "Manejo da Base",
    montar: (el) => montarManejo(el, { admin: ehAdmin(), subtitulo: (d) => subtitulo("manejo", d) }),
    recarregar: recarregarManejo,
  },
  "config-manejo": {
    titulo: "Configurações do manejo da base",
    fixo: "Quem justifica, os dias de cada regra, o prazo e os vendedores da central",
    pai: "manejo",
    admin: true,
    sempreMonta: true,
    pendente: configManejoTemAlteracoes,
    montar: (el) => montarConfigManejo(el, { aoSalvar: () => app.remontar.add("manejo") }),
  },
  crm: {
    nome: "CRM",
    titulo: "CRM dos clientes",
    montar: (el) => montarCrm(el, { admin: ehAdmin(), subtitulo: (d) => subtitulo("crm", d) }),
    recarregar: recarregarCrm,
  },
  "config-crm": {
    titulo: "Configurações do CRM",
    fixo: "Os números de cada indicador, o mix ideal de cada segmento e os custos industriais",
    pai: "crm",
    admin: true,
    sempreMonta: true,
    pendente: configCrmTemAlteracoes,
    montar: (el) => montarConfigCrm(el, { aoSalvar: () => app.remontar.add("crm") }),
  },
  inadimplencia: {
    nome: "Inadimplência",
    titulo: "Inadimplência",
    montar: (el) => montarInadimplencia(el, { admin: ehAdmin(), subtitulo: (d) => subtitulo("inadimplencia", d) }),
    recarregar: recarregarInadimplencia,
  },
  rh: { // só o administrador: a Gestão do RH, na pasta RH do menu (quem é do RH a vê na própria Gestão)
    nome: "Gestão do RH",
    titulo: "Gestão do RH",
    fixo: "Sua agenda do mês, as tarefas e os prazos das entregas",
    admin: true,
    pendente: rhTemAlteracoes,
    montar: (el) => montarRh(el, { rota: "rh" }),
  },
  custo_pessoal: { // RH: os extratos mensais da folha viram o custo por setor (custopessoal.js, bi/custo_pessoal.py)
    nome: "Custo Pessoal",
    titulo: "Custo Pessoal",
    fixo: "Os extratos mensais da folha viram o custo de cada setor, com o Excel para baixar",
    montar: (el) => montarCustoPessoal(el),
  },
  sincronizacao: {
    nome: "Sincronização",
    titulo: "Sincronização",
    fixo: "Quando o site recebeu os dados do ERP, o que o coletor está fazendo e o pedido de uma leitura na hora",
    sempreMonta: true, // ao voltar para a página, ela volta a perguntar ao site (parou ao sair)
    montar: (el) => montarSincronizacao(el, { aoReceber: conferirDados }),
  },
  usuarios: {
    titulo: "Usuários e acessos",
    fixo: "Quem entra no painel, quais páginas e quais vendedores cada pessoa vê",
    admin: true,
    sempreMonta: true,
    pendente: usuariosTemAlteracoes,
    montar: (el) => montarUsuarios(el, {
      eu: app.usuario,
      aoSalvarEu: (u) => { app.usuario = { ...app.usuario, ...u }; mostrarUsuario(app.usuario); },
    }),
  },
};

const TEXTO_SUBTITULO = {
  metas: (d) => `${d.periodo.rotulo} · ${d.visao.titulo}`,
  projecoes: (d) => `Faturamento bruto · ${d.periodo.de} a ${d.periodo.ate}`,
  sugestao: (d) => `Meta de ${d.mes.rotulo_meta} · base ${d.mes.rotulo_base} · ${d.estado}`,
  premiacoes: (d) => `${d.mes.rotulo[0].toUpperCase()}${d.mes.rotulo.slice(1)} · ${{ supervisores: "Supervisores", comissao: "Comissão" }[d.aba] || "Vendedores"} · ${d.situacao === "final" ? "mês fechado" : "prevista"}`,
  devolucoes: (d) => `${d.mes.rotulo[0].toUpperCase()}${d.mes.rotulo.slice(1)} · ${{ resumo: "Resumo", entrega: "Na entrega", cliente: "No cliente", vendedores: "Vendedores" }[d.aba]} · ${d.situacao === "final" ? "mês fechado" : "em andamento"}`,
  assistente: () => "Pergunte sobre vendas, clientes, produtos e metas",
  gestao: () => "Sua agenda e os objetivos, as campanhas e o histórico de cada vendedor, por região",
  credito: subtituloCredito,
  manejo: (d) => (d.rodada
    ? `Lista de ${d.rodada.rotulo} · ${d.rodada.aberta ? `prazo ${fmt.dataCurta(d.rodada.prazo)}` : `prazo encerrado em ${fmt.dataCurta(d.rodada.prazo)}`}`
    : "Sugestões para a central e para inativação"),
  crm: (d) => `Nota de 0 a 100 · semestre de ${fmt.dataCurta(d.regras.periodo.ini)} a ${fmt.dataCurta(d.regras.periodo.fim)}`,
  inadimplencia: (d) => `${{ geral: "Visão geral", cobranca: "Lista de cobrança", vendedores: "Vendedores", pagamento: "Pagamento" }[d.aba]} · ${d.modo === "titulos" ? "títulos em aberto vencidos" : "parcelas em aberto vencidas"} há mais de ${d.tolerancia} dias · posição de ${fmt.dataCurta(d.hoje)}`,
};

// O subtítulo do topo mostra o filtro e a data dos dados da página aberta.
function subtitulo(rota, d) {
  app.dados[rota] = d;
  if (app.rota !== rota) return; // a resposta chegou depois de trocar de página
  document.getElementById("subtitulo-pagina").innerHTML = `<span>${esc(TEXTO_SUBTITULO[rota](d))}</span>
    <span class="ponto"><span class="pulso"></span>dados até ${fmt.semana(d.data_ref)}, ${fmt.dataCurta(d.data_ref)}</span>`;
}

function paginasPermitidas() {
  const admin = app.usuario.papel === "admin";
  return Object.keys(PAGINAS).filter((r) => (PAGINAS[r].admin ? admin
    : admin || app.usuario.paginas.includes(PAGINAS[r].pai || r)));
}

function rodape() {
  const e = app.estado || {};
  // No VPS os dados chegam prontos do computador da empresa; no PC, o administrador vê se o envio ao VPS deu certo.
  const origem = e.modo === "vps"
    ? `<span>Recebidos no servidor em ${fmt.dataHora(e.recebido_em)}</span>`
    : `<span>Cache local gerado em ${fmt.dataHora(e.extraido_em)}</span>`;
  const envio = e.envio && app.usuario?.papel === "admin"
    ? `<span>${e.envio.erro ? `Envio ao servidor falhou: ${esc(e.envio.erro)}` : `Enviado ao servidor em ${fmt.dataHora(e.envio.enviado_em)}`}</span>`
    : "";
  // O coletor lê o ERP em uso, e não uma cópia: a hora é a da leitura.
  const fonte = e.origem === "coletor" ? "ERP lido em" : "cópia do ERP de";
  document.getElementById("rodape").innerHTML = `
    <span>Fonte: ${fonte} ${fmt.dataHora(e.banco_copia)}</span>
    ${origem}${envio}
    <span>Metas: aprovadas no painel, METAS.xlsx e METAS PRODUTOS.xlsx</span>
    <span>Laticínio Mais Vida</span>`;
}

// A página que abre quando o link não pede nenhuma (ou pede uma que a pessoa não pode ver): a Gestão; para quem não
// tem a Gestão, a primeira da barra lateral, na ordem que a pessoa escolheu.
function paginaInicial(permitidas) {
  if (permitidas.includes("gestao")) return "gestao";
  const primeira = primeiraPagina();
  return permitidas.includes(primeira) ? primeira : permitidas[0];
}

async function rotear() {
  const permitidas = paginasPermitidas();
  const pedida = location.hash.replace(/^#\/?/, "").split("?")[0];
  const rota = permitidas.includes(pedida) ? pedida : paginaInicial(permitidas);
  const pendente = PAGINAS[app.rota]?.pendente;
  if (app.rota && app.rota !== rota && pendente && pendente() &&
      !confirm("Há alterações não salvas nesta página. Sair mesmo assim?")) {
    history.replaceState(null, "", "#/" + app.rota);
    return;
  }
  if (!rota) {
    document.getElementById("app").innerHTML = `<div class="cartao vazio">${icone("cadeado")}<p>Seu acesso ainda não tem nenhuma página liberada. Fale com o administrador.</p></div>`;
    return;
  }
  if (rota !== pedida) history.replaceState(null, "", "#/" + rota);
  app.rota = rota;
  marcarPagina(PAGINAS[rota].pai || rota);
  Object.keys(PAGINAS).forEach((r) => { document.getElementById(`pagina-${r}`).hidden = r !== rota; });
  const p = PAGINAS[rota];
  document.getElementById("titulo-pagina").textContent = p.titulo;
  document.title = `${p.titulo} · Mais Vida`;
  const sub = document.getElementById("subtitulo-pagina");
  if (p.fixo) {
    const volta = p.pai ? `<a class="link-voltar" href="#/${p.pai}">${icone("voltar")}${esc(PAGINAS[p.pai].nome)}</a>` : "";
    sub.innerHTML = `${volta}<span>${esc(p.fixo)}</span>`;
  }
  if (p.sempreMonta || !app.montadas.has(rota) || app.remontar.has(rota)) {
    app.montadas.add(rota);
    app.remontar.delete(rota);
    if (!p.fixo) sub.innerHTML = "<span>Carregando…</span>";
    p.montar(document.getElementById(`pagina-${rota}`));
  } else if (app.dados[rota]) {
    subtitulo(rota, app.dados[rota]); // volta o subtítulo da página depois de passar por outra
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function aguardarDados() {
  const tela = document.getElementById("tela-preparo");
  for (;;) {
    try {
      app.estado = await api("/api/estado");
      if (app.estado.pronto) break;
      tela.hidden = false;
      document.getElementById("preparo-etapa").textContent =
        app.estado.atualizacao.erro ? `Erro: ${app.estado.atualizacao.erro}` : (app.estado.atualizacao.etapa || "Lendo a cópia do banco…");
    } catch {
      document.getElementById("preparo-etapa").textContent = "Aguardando o servidor…";
      tela.hidden = false;
    }
    await new Promise((r) => setTimeout(r, 1500));
  }
  tela.hidden = true;
}

function botaoAtualizar() {
  const btn = document.getElementById("btn-atualizar");
  const rotulo = btn.querySelector(".rotulo");
  btn.addEventListener("click", async () => {
    if (btn.classList.contains("girando")) return;
    btn.classList.add("girando");
    rotulo.textContent = "Atualizando…";
    try {
      await api("/api/atualizar", { method: "POST" });
      await acompanharAtualizacao(rotulo);
    } catch (e) {
      toast(e.message, "erro");
    } finally {
      btn.classList.remove("girando");
      rotulo.textContent = "Atualizar dados";
    }
  });
}

async function acompanharAtualizacao(rotulo) {
  const antes = app.estado?.extraido_em;
  for (;;) {
    await new Promise((r) => setTimeout(r, 1200));
    const e = await api("/api/estado");
    if (rotulo && e.atualizacao.etapa) rotulo.textContent = e.atualizacao.etapa + "…";
    if (!e.atualizacao.atualizando) {
      app.estado = e;
      if (e.atualizacao.erro) throw new Error("Falha ao ler o banco: " + e.atualizacao.erro);
      if (e.extraido_em !== antes) aoTrocarDados();
      else toast("Os dados já estavam atualizados");
      return;
    }
  }
}

async function aoTrocarDados() {
  app.opcoes = await api("/api/opcoes");
  rodape();
  toast(`Dados atualizados até ${fmt.dataCurta(app.estado.data_ref)}`);
  PAGINAS_DE_DADOS.forEach((p) => {
    if (p === app.rota) PAGINAS[p].recarregar();
    else if (app.montadas.has(p)) app.remontar.add(p);
  });
}

// Confere se chegaram dados novos (a cada minuto, e na hora em que a página Sincronização vê uma leitura terminar).
async function conferirDados() {
  try {
    const antes = app.estado?.extraido_em;
    const e = await api("/api/estado");
    app.estado = e;
    if (!e.atualizacao.atualizando && e.extraido_em && e.extraido_em !== antes) aoTrocarDados();
    else rodape(); // situação do envio ao VPS
  } catch { /* servidor fora do ar: tenta de novo no próximo ciclo */ }
}

function vigiar() {
  setInterval(conferirDados, 60000);
}

async function iniciar() {
  preencherIcones(document);
  ligarTema(document.getElementById("btn-tema"));
  ligarLateral();
  const sessao = await api("/api/sessao");
  if (!sessao.usuario) return irParaLogin();
  app.usuario = sessao.usuario;
  mostrarUsuario(app.usuario);
  mostrarPaginas(paginasPermitidas());
  montarPastas(ehAdmin()); // o administrador vê as páginas em pastas por setor
  aplicarOrdem(app.usuario.login); // a ordem das páginas que esta pessoa escolheu neste navegador
  ligarMenuUsuario();
  botaoAtualizar();
  await aguardarDados();
  document.body.dataset.modo = app.estado.modo; // no VPS some o que só existe no PC (Atualizar dados)
  app.opcoes = await api("/api/opcoes");
  rodape();
  window.addEventListener("hashchange", rotear);
  await rotear();
  vigiar();
  // a agenda fica na Gestão (e, para o administrador, também na Gestão do RH): quem tem a página é cobrado pelos
  // atrasos em qualquer página do painel
  if (paginasPermitidas().includes("gestao")) ligarAvisos("gestao");
}

iniciar().catch((e) => toast(e.message, "erro"));
