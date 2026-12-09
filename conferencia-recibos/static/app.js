"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const CAMPOS = ["salario_base", "horas_extras", "adicionais", "outros_proventos", "dependentes",
  "vale_transporte", "outros_descontos", "inss_informado", "irrf_informado", "observacoes"];
const EDITAVEL = ["pendente", "em_conferencia"];
const ORDEM = ["pendente", "em_conferencia", "gerado", "enviado"];

let atual = null;      // recibo aberto
let salvo = {};        // valores gravados do formulário
let timerCalc = null;
let timerBusca = null;

// ---------------------------------------------------------------- utilidades
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const moeda = (v) => Number(v || 0).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const comp = (c) => { const [a, m] = c.split("-"); return `${m}/${a}`; };
const dataBR = (d) => { const [dia, hora] = d.split(" "); const [a, m, dd] = dia.split("-"); return `${dd}/${m}/${a} ${hora.slice(0, 5)}`; };

function responsavel() { return $("#responsavel").value.trim(); }

function toast(msg, tipo = "ok") {
  const t = document.createElement("div");
  t.className = `toast ${tipo === "erro" ? "erro" : ""}`;
  t.textContent = msg;
  $("#toasts").appendChild(t);
  setTimeout(() => t.remove(), tipo === "erro" ? 5000 : 3000);
}

async function api(metodo, url, corpo) {
  const opts = { method: metodo, headers: { "X-Responsavel": responsavel() } };
  if (corpo !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify({ ...corpo, responsavel: responsavel() });
  }
  const resp = await fetch(BASE + url, opts);
  const dados = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(dados.erro || `Erro ${resp.status}`);
  return dados;
}

function exigirResponsavel() {
  if (responsavel()) return true;
  toast("Informe o responsável (no painel à esquerda) antes de continuar.", "erro");
  $("#responsavel").focus();
  return false;
}

// ---------------------------------------------------------------- lista e resumo
async function carregarResumo() {
  const r = await api("GET", "/api/resumo");
  $$("#contadores b").forEach((b) => { b.textContent = r[b.dataset.k] ?? 0; });
}

async function carregarLista() {
  const p = new URLSearchParams({ q: $("#busca").value, status: $("#filtroStatus").value });
  const itens = await api("GET", `/api/recibos?${p}`);
  const ul = $("#lista");
  if (!itens.length) {
    ul.innerHTML = `<li class="nada">Nenhum recibo encontrado.</li>`;
    return;
  }
  ul.innerHTML = itens.map((r) => `
    <li data-id="${r.id}" class="${atual && atual.id === r.id ? "ativo" : ""}">
      <div class="linha">
        <span class="nome">${esc(r.nome)}</span>
        <span class="badge b-${r.status}">${esc(r.status_label)}</span>
      </div>
      <div class="meta">${esc(r.empresa)}</div>
      <div class="meta forte">${comp(r.competencia)} · R$ ${moeda(r.liquido)}</div>
    </li>`).join("");
}

async function atualizarTudo() {
  await Promise.all([carregarResumo(), carregarLista()]);
}

// ---------------------------------------------------------------- detalhe
async function abrir(id) {
  if (atual && sujo() && atual.id !== id && !confirm("Há correções não salvas. Descartar e abrir outro recibo?")) return;
  try {
    render(await api("GET", `/api/recibos/${id}`));
    $$("#lista li").forEach((li) => li.classList.toggle("ativo", Number(li.dataset.id) === id));
  } catch (e) { toast(e.message, "erro"); }
}

function render(r) {
  atual = r;
  $("#vazio").hidden = true;
  $("#detalhe").hidden = false;
  $("#acoes").hidden = false;
  $("#dNome").textContent = r.colaborador_nome;
  $("#dSub").textContent = `${r.empresa_nome} · competência ${comp(r.competencia)} · recibo nº ${r.id}`;
  const badge = $("#dBadge");
  badge.className = `badge b-${r.status}`;
  badge.textContent = r.status_label;

  // etapas
  const idx = r.status === "erro" ? 2 : ORDEM.indexOf(r.status);
  $$("#etapas li").forEach((li, i) => {
    li.classList.toggle("feito", i < idx || (r.status === "enviado" && i === idx));
    li.classList.toggle("atual", i === idx && r.status !== "enviado");
  });
  $("#etapas").classList.toggle("com-erro", r.status === "erro");
  const ultimoErro = r.envios.find((e) => !e.sucesso);
  $("#avisoErro").hidden = r.status !== "erro";
  if (r.status === "erro" && ultimoErro) {
    $("#avisoErro").textContent = `Falha no envio por ${ultimoErro.canal} em ${dataBR(ultimoErro.data)}` +
      (ultimoErro.observacao ? ` — ${ultimoErro.observacao}` : "") + ". Registre um novo envio ou reabra o recibo.";
  }

  // formulário
  const form = $("#form");
  salvo = {};
  CAMPOS.forEach((c) => {
    const v = r[c] ?? "";
    form.elements[c].value = v;
    salvo[c] = String(v);
  });
  const podeEditar = EDITAVEL.includes(r.status);
  CAMPOS.forEach((c) => { form.elements[c].disabled = !podeEditar; });
  marcarAlterados();
  mostrarCalculo(r.calc, r.svg);

  // histórico
  $("#historico").innerHTML = r.historico.map((h) => `
    <li><span class="quando">${dataBR(h.data)} · ${esc(h.responsavel)}</span><br>
    <b>${esc(h.acao)}</b>${h.detalhe ? `<span class="det">${esc(h.detalhe)}</span>` : ""}</li>`).join("")
    || "<li>Sem registros.</li>";

  renderAcoes();
}

function mostrarCalculo(calc, svg) {
  $("#recibo").innerHTML = svg;
  $("#rVenc").textContent = moeda(calc.total_vencimentos);
  $("#rDesc").textContent = moeda(calc.total_descontos);
  $("#rLiq").textContent = "R$ " + moeda(calc.liquido);
  $("#rFgts").textContent = moeda(calc.fgts);
  const f = $("#form").elements;
  f.inss_informado.placeholder = `calculado: ${Number(calc.inss_calculado).toFixed(2)}`;
  f.irrf_informado.placeholder = `calculado: ${Number(calc.irrf_calculado).toFixed(2)}`;
}

function valoresForm() {
  const f = $("#form").elements;
  return Object.fromEntries(CAMPOS.map((c) => [c, f[c].value]));
}

function sujo() {
  if (!atual || !EDITAVEL.includes(atual.status)) return false;
  const v = valoresForm();
  return CAMPOS.some((c) => !iguais(v[c], salvo[c]));
}

function iguais(a, b) {
  if (a === b) return true;
  const na = a === "" ? null : Number(a), nb = b === "" ? null : Number(b);
  return na !== null && nb !== null && !Number.isNaN(na) && na === nb;
}

function marcarAlterados() {
  const v = valoresForm();
  CAMPOS.forEach((c) => $("#form").elements[c].classList.toggle("alterado", !iguais(v[c], salvo[c])));
}

// ---------------------------------------------------------------- barra de ações
function renderAcoes() {
  const r = atual;
  const bar = $("#acoes");
  const dirty = sujo();
  let html = "";
  if (r.status === "pendente") {
    html = `
      <button class="btn" data-a="salvar" ${dirty ? "" : "disabled"}>Salvar correções</button>
      <button class="btn primario" data-a="iniciar">Iniciar conferência</button>
      ${dirty ? `<span class="msg">Há correções não salvas.</span>` : ""}
      <div class="dir"><button class="btn link perigo" data-a="excluir">Excluir recibo</button></div>`;
  } else if (r.status === "em_conferencia") {
    html = `
      <button class="btn" data-a="salvar" ${dirty ? "" : "disabled"}>Salvar correções</button>
      <label><input type="checkbox" id="chkConferi" ${dirty ? "disabled" : ""}> Conferi todos os dados deste recibo</label>
      ${dirty ? `<span class="msg">Salve as correções antes de confirmar.</span>` : ""}
      <div class="dir">
        <button class="btn link" data-a="reabrir">Voltar para pendente</button>
        <button class="btn primario" data-a="confirmar" disabled>Confirmar e gerar PDF</button>
      </div>`;
  } else if (r.status === "gerado") {
    html = `
      <button class="btn" data-a="pdf">Baixar PDF</button>
      <button class="btn primario" data-a="envio">Registrar envio</button>
      <div class="dir"><button class="btn link" data-a="reabrir">Reabrir para correção</button></div>`;
  } else if (r.status === "erro") {
    html = `
      <button class="btn" data-a="pdf">Baixar PDF</button>
      <button class="btn primario" data-a="envio">Registrar novo envio</button>
      <div class="dir"><button class="btn link" data-a="reabrir">Reabrir para correção</button></div>`;
  } else {
    html = `<button class="btn" data-a="pdf">Baixar PDF</button>`;
  }
  bar.innerHTML = html;
  const chk = $("#chkConferi");
  if (chk) chk.addEventListener("change", () => { $('[data-a="confirmar"]').disabled = !chk.checked || sujo(); });
}

async function executar(acao) {
  const r = atual;
  if (acao !== "pdf" && !exigirResponsavel()) return;
  try {
    if (acao === "salvar") {
      render(await api("PUT", `/api/recibos/${r.id}`, { campos: valoresForm() }));
      toast("Correções salvas.");
    } else if (acao === "iniciar") {
      if (sujo()) await api("PUT", `/api/recibos/${r.id}`, { campos: valoresForm() });
      render(await api("POST", `/api/recibos/${r.id}/iniciar`, {}));
      toast("Conferência iniciada.");
    } else if (acao === "confirmar") {
      render(await api("POST", `/api/recibos/${r.id}/confirmar`, { conferido: $("#chkConferi")?.checked }));
      toast("Recibo conferido e PDF gerado.");
      await baixarPdf();
    } else if (acao === "pdf") {
      await baixarPdf();
      return;
    } else if (acao === "envio") {
      $("#formEnvio").reset();
      $("#dlgEnvio").showModal();
      return;
    } else if (acao === "reabrir") {
      $("#formReabrir").reset();
      $("#dlgReabrir").showModal();
      return;
    } else if (acao === "excluir") {
      if (!confirm(`Excluir o recibo nº ${r.id} de ${r.colaborador_nome}?`)) return;
      await api("DELETE", `/api/recibos/${r.id}`);
      fechar();
      toast("Recibo excluído.");
    }
    await atualizarTudo();
  } catch (e) { toast(e.message, "erro"); }
}

function fechar() {
  atual = null;
  $("#detalhe").hidden = true;
  $("#acoes").hidden = true;
  $("#vazio").hidden = false;
}

async function baixarPdf() {
  const resp = await fetch(`${BASE}/api/recibos/${atual.id}/pdf`, { headers: { "X-Responsavel": responsavel() } });
  if (!resp.ok) {
    const d = await resp.json().catch(() => ({}));
    throw new Error(d.erro || "Não foi possível gerar o PDF.");
  }
  const blob = await resp.blob();
  const nome = (resp.headers.get("Content-Disposition") || "").match(/filename="?([^";]+)"?/)?.[1] || "recibo.pdf";
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: nome });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  const r = await api("GET", `/api/recibos/${atual.id}`);
  render(r);
}

// ---------------------------------------------------------------- recálculo ao vivo
function aoEditar() {
  marcarAlterados();
  renderAcoes();
  clearTimeout(timerCalc);
  timerCalc = setTimeout(async () => {
    try {
      const d = await api("POST", "/api/calcular", { recibo_id: atual.id, campos: valoresForm() });
      mostrarCalculo(d.calc, d.svg);
    } catch (e) { toast(e.message, "erro"); }
  }, 250);
}

// ---------------------------------------------------------------- modais
async function abrirNovo() {
  if (!exigirResponsavel()) return;
  const cols = (await api("GET", "/api/colaboradores")).filter((c) => c.ativo);
  if (!cols.length) {
    toast("Cadastre um colaborador em Cadastros primeiro.", "erro");
    return;
  }
  $("#selColab").innerHTML = cols.map((c) => `<option value="${c.id}">${esc(c.nome)} - ${esc(c.empresa)}</option>`).join("");
  const hoje = new Date();
  $("#inpComp").value = `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, "0")}`;
  $("#dlgNovo").showModal();
}

function ligarModais() {
  $$("[data-fechar]").forEach((b) => b.addEventListener("click", () => b.closest("dialog").close()));

  $("#formNovo").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = ev.target.elements;
    try {
      const r = await api("POST", "/api/recibos", { colaborador_id: Number(f.colaborador_id.value), competencia: f.competencia.value });
      $("#dlgNovo").close();
      $("#busca").value = "";
      $("#filtroStatus").value = "";
      render(r);
      await atualizarTudo();
      toast("Recibo criado com os dados do colaborador.");
    } catch (e) { toast(e.message, "erro"); }
  });

  $("#formEnvio").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = ev.target.elements;
    try {
      const r = await api("POST", `/api/recibos/${atual.id}/envio`, {
        canal: f.canal.value, sucesso: f.sucesso.value === "1", observacao: f.observacao.value,
      });
      $("#dlgEnvio").close();
      render(r);
      await atualizarTudo();
      toast(r.status === "enviado" ? "Envio registrado." : "Falha de envio registrada.", r.status === "enviado" ? "ok" : "erro");
    } catch (e) { toast(e.message, "erro"); }
  });

  $("#formReabrir").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      const r = await api("POST", `/api/recibos/${atual.id}/reabrir`, { motivo: ev.target.elements.motivo.value });
      $("#dlgReabrir").close();
      render(r);
      await atualizarTudo();
      toast("Recibo reaberto para correção.");
    } catch (e) { toast(e.message, "erro"); }
  });

  $("#recibo").addEventListener("click", () => {
    $("#zoomConteudo").innerHTML = $("#recibo").innerHTML;
    $("#dlgZoom").showModal();
  });
}

// ---------------------------------------------------------------- início
function iniciar() {
  const resp = $("#responsavel");
  resp.value = localStorage.getItem("responsavel") || "";
  resp.addEventListener("input", () => localStorage.setItem("responsavel", resp.value.trim()));

  $("#btnNovo").addEventListener("click", abrirNovo);
  $("#btnNovo2").addEventListener("click", abrirNovo);
  $("#busca").addEventListener("input", () => { clearTimeout(timerBusca); timerBusca = setTimeout(carregarLista, 200); });
  $("#filtroStatus").addEventListener("change", carregarLista);
  $("#lista").addEventListener("click", (ev) => {
    const li = ev.target.closest("li[data-id]");
    if (li) abrir(Number(li.dataset.id));
  });
  $("#form").addEventListener("input", aoEditar);
  $("#form").addEventListener("submit", (ev) => ev.preventDefault());
  $("#acoes").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-a]");
    if (b && !b.disabled) executar(b.dataset.a);
  });
  window.addEventListener("beforeunload", (ev) => { if (sujo()) { ev.preventDefault(); ev.returnValue = ""; } });

  ligarModais();
  atualizarTudo().catch((e) => toast(e.message, "erro"));

  // aberto a partir do Histórico: /conferencia/?recibo=12
  const pedido = Number(new URLSearchParams(location.search).get("recibo"));
  if (pedido) abrir(pedido).catch((e) => toast(e.message, "erro"));
}

iniciar();
