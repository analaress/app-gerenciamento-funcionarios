// ================================
// UTILIDADES
// ================================

const MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho",
    "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"];

const STATUS_TEXTO = {
    pendente: "Pendente", em_conferencia: "Em conferência", gerado: "Gerado", enviado: "Enviado", erro: "Com erro",
    PENDENTE: "Pendente", EM_CONFERENCIA: "Em conferência", GERADO: "Gerado", ENVIADO: "Enviado",
    ERRO_GERACAO: "Erro ao gerar", ERRO_ENVIO: "Erro no envio"
};

function esc(valor) {
    return String(valor ?? "").replace(/[&<>"']/g, (c) => (
        { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
    ));
}

async function pegarJSON(url, opcoes) {
    const resposta = await fetch(url, opcoes);
    const dados = await resposta.json().catch(() => null);
    if (!resposta.ok) {
        let detalhe = dados && (dados.detail || dados.erro);
        if (Array.isArray(detalhe)) {
            detalhe = detalhe.map((d) => `${(d.loc || []).slice(-1)[0] || ""}: ${d.msg}`).join("; ");
        }
        throw new Error(detalhe || `HTTP ${resposta.status}`);
    }
    return dados;
}

function aviso(mensagem, tipo) {
    const caixa = document.getElementById("avisos");
    if (!caixa) return;
    const item = document.createElement("div");
    item.className = "aviso" + (tipo === "erro" ? " erro" : "");
    item.textContent = mensagem;
    caixa.appendChild(item);
    setTimeout(() => item.remove(), 4000);
}

function formatarCPF(cpf) {
    const d = String(cpf || "").replace(/\D/g, "");
    return d.length === 11 ? `${d.slice(0, 3)}.${d.slice(3, 6)}.${d.slice(6, 9)}-${d.slice(9)}` : (cpf || "");
}

function iniciais(nome) {
    const partes = String(nome || "").trim().split(/\s+/).filter(Boolean);
    if (!partes.length) return "?";
    return (partes[0][0] + (partes.length > 1 ? partes[1][0] : "")).toUpperCase();
}

function dataBR(iso) {
    if (!iso) return "–";
    const [a, m, d] = String(iso).slice(0, 10).split("-");
    return `${d}/${m}/${a}`;
}

function competenciaTexto(competencia) {
    const [a, m] = String(competencia || "").split("-");
    return MESES[Number(m) - 1] ? `${MESES[Number(m) - 1]}/${a}` : (competencia || "–");
}

function moeda(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function tempoDeEmpresa(iso) {
    if (!iso) return "–";
    const inicio = new Date(String(iso).slice(0, 10) + "T00:00:00");
    const hoje = new Date();
    let meses = (hoje.getFullYear() - inicio.getFullYear()) * 12 + (hoje.getMonth() - inicio.getMonth());
    if (hoje.getDate() < inicio.getDate()) meses -= 1;
    if (meses < 0) return "–";
    const anos = Math.floor(meses / 12);
    const resto = meses % 12;
    const partes = [];
    if (anos) partes.push(anos === 1 ? "1 ano" : `${anos} anos`);
    if (resto) partes.push(resto === 1 ? "1 mês" : `${resto} meses`);
    return partes.length ? partes.join(" e ") : "Menos de 1 mês";
}

function icone(nome, classe) {
    return `<svg class="icone${classe ? " " + classe : ""}" aria-hidden="true"><use href="#i-${nome}"></use></svg>`;
}

// erro inesperado ao carregar uma tela: registra no console e avisa na tela
function registrarErro(erro) {
    console.error(erro);
    aviso("Não foi possível carregar os dados: " + erro.message, "erro");
}

function etiquetaStatus(status) {
    return `<span class="etiqueta ${esc(status)}">${esc(STATUS_TEXTO[status] || status || "–")}</span>`;
}

function etiquetaTipo(tipo) {
    return tipo === "RECIBO"
        ? `<span class="etiqueta tipo-recibo">Recibo</span>`
        : `<span class="etiqueta tipo-rescisao">Rescisão</span>`;
}


// ================================
// NAVEGAÇÃO DO MENU
// ================================

const menuItems = document.querySelectorAll(".menu-item");
const pages = document.querySelectorAll(".page");

function irPara(pageId) {
    const item = document.querySelector(`.menu-item[data-page="${pageId}"]`);
    if (item) item.click(); // o clique também avisa o rescisoes.js
}

menuItems.forEach((item) => {
    item.addEventListener("click", () => {
        const pageId = item.dataset.page;

        menuItems.forEach((menuItem) => menuItem.classList.remove("active"));
        item.classList.add("active");

        pages.forEach((page) => page.classList.remove("active-page"));
        const selectedPage = document.getElementById(pageId);
        if (selectedPage) selectedPage.classList.add("active-page");

        if (pageId === "dashboard") carregarDashboard().catch(registrarErro);
        if (pageId === "empresa") carregarEmpresas().catch(registrarErro);
        if (pageId === "colaboradores") carregarColaboradores().catch(registrarErro);
        if (pageId === "historico") carregarResumoHistorico().catch(registrarErro);
    });
});

// links "Gerenciar", "Ver todos"...
document.addEventListener("click", (evento) => {
    const link = evento.target.closest("[data-ir]");
    if (link) irPara(link.dataset.ir);
});


// ================================
// DASHBOARD
// ================================

function preencher(id, valor) {
    const el = document.getElementById(id);
    if (el) el.textContent = valor;
}

async function carregarDashboard() {
    const hoje = new Date().toLocaleDateString("pt-BR", {
        weekday: "long", day: "numeric", month: "long", year: "numeric"
    });
    preencher("d-data", hoje);

    const [resumoRecibos, rescisoes, colaboradores, recibos, historico] = await Promise.allSettled([
        pegarJSON("/conferencia/api/resumo"),
        pegarJSON("/rescisoes"),
        pegarJSON("/colaboradores/"),
        pegarJSON("/conferencia/api/recibos"),
        pegarJSON("/historico")
    ]);

    let aguardando = 0;
    let processando = 0;

    if (resumoRecibos.status === "fulfilled") {
        const r = resumoRecibos.value;
        const pendentes = (r.pendente || 0) + (r.em_conferencia || 0);
        preencher("d-rec-pend", pendentes);
        preencher("d-rec-ger", (r.gerado || 0) + (r.erro || 0));
        preencher("d-rec-env", r.enviado || 0);
        aguardando += (r.gerado || 0) + (r.erro || 0);
        processando += pendentes;
    }

    if (rescisoes.status === "fulfilled") {
        const lista = rescisoes.value;
        const conta = (...status) => lista.filter((r) => status.includes(r.status)).length;
        const pendentes = conta("PENDENTE", "EM_CONFERENCIA", "ERRO_GERACAO");
        preencher("d-resc-pend", pendentes);
        preencher("d-resc-ger", conta("GERADO", "ERRO_ENVIO"));
        aguardando += conta("GERADO", "ERRO_ENVIO");
        processando += pendentes;
    }

    preencher("d-aguardando", aguardando);
    const alerta = document.getElementById("d-alerta");
    if (alerta) {
        alerta.hidden = processando === 0;
        preencher("d-alerta-texto", `${processando} documento(s) aguardando processamento`);
    }

    if (colaboradores.status === "fulfilled") {
        const lista = colaboradores.value;
        const desligados = lista.filter((c) => c.situacao === "DESLIGADO").length;
        preencher("d-col-ativos", lista.length - desligados);
        preencher("d-col-desl", desligados);
        preencher("d-col-total", lista.length);
    }

    // atividade recente: recibos + documentos do histórico, do mais novo para o mais antigo
    const linhas = [];
    if (recibos.status === "fulfilled") {
        recibos.value.forEach((r) => linhas.push({
            nome: r.nome, sub: "", empresa: r.empresa, tipo: "RECIBO",
            referencia: competenciaTexto(r.competencia), status: r.status,
            quando: r.atualizado_em || ""
        }));
    }
    if (historico.status === "fulfilled") {
        // os recibos já vêm da conferência (acima); do histórico entram as rescisões
        historico.value.filter((h) => h.tipo !== "RECIBO").forEach((h) => linhas.push({
            nome: h.colaborador_nome, sub: formatarCPF(h.colaborador_cpf), empresa: h.empresa, tipo: h.tipo,
            referencia: h.tipo === "RECIBO" ? (h.referencia || "–") : dataBR(h.data_geracao),
            status: h.status, quando: h.data_envio || h.data_geracao || ""
        }));
    }
    linhas.sort((a, b) => String(b.quando).localeCompare(String(a.quando)));

    const corpo = document.getElementById("d-atividade");
    if (corpo) {
        corpo.innerHTML = linhas.length
            ? linhas.slice(0, 6).map((l) => `
                <tr>
                    <td><div class="nome">${esc(l.nome)}</div>${l.sub ? `<div class="sub">${esc(l.sub)}</div>` : ""}</td>
                    <td>${esc(l.empresa)}</td>
                    <td>${etiquetaTipo(l.tipo)}</td>
                    <td>${esc(l.referencia)}</td>
                    <td>${etiquetaStatus(l.status)}</td>
                </tr>`).join("")
            : `<tr><td colspan="5" class="tabela-vazia">Nenhuma atividade ainda.</td></tr>`;
    }
}


// ================================
// COLABORADORES (lista + detalhe)
// ================================

const col = { todos: [], empresas: [], nomesEmpresas: {}, filtro: "", busca: "", selecionado: null };

async function carregarColaboradores() {
    const lista = document.getElementById("col-lista");
    if (!lista) return;
    try {
        const [colaboradores, empresas] = await Promise.all([pegarJSON("/colaboradores/"), pegarJSON("/empresas")]);
        col.todos = colaboradores;
        col.empresas = empresas;
        col.nomesEmpresas = Object.fromEntries(empresas.map((e) => [e.id, e.nome_fantasia || e.razao_social]));
        desenharColaboradores();
        if (col.selecionado) mostrarColaborador(col.selecionado);
    } catch (erro) {
        lista.innerHTML = `<p class="tabela-vazia">Não foi possível carregar: ${esc(erro.message)}</p>`;
    }
}

function semAcento(texto) {
    return String(texto || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

function desenharColaboradores() {
    const lista = document.getElementById("col-lista");
    const busca = semAcento(col.busca);
    const digitos = col.busca.replace(/\D/g, "");

    const visiveis = col.todos.filter((c) => {
        const situacao = c.situacao || "ATIVO";
        if (col.filtro && situacao !== col.filtro) return false;
        if (!busca) return true;
        return semAcento(c.nome).includes(busca)
            || semAcento(col.nomesEmpresas[c.empresa_id]).includes(busca)
            || (digitos && String(c.cpf).includes(digitos));
    });

    lista.innerHTML = visiveis.length
        ? visiveis.map((c) => `
            <button type="button" class="item-lista${c.id === col.selecionado ? " ativo" : ""}" data-id="${c.id}">
                <div class="avatar c${c.id % 6}">${esc(iniciais(c.nome))}</div>
                <div class="info">
                    <div class="topo">
                        <span class="nome">${esc(c.nome)}</span>
                        <span class="bolinha${c.situacao === "DESLIGADO" ? " desligado" : ""}"></span>
                    </div>
                    <div class="meta">${esc(c.cargo)}</div>
                    <div class="meta">${esc(col.nomesEmpresas[c.empresa_id] || "")}</div>
                </div>
            </button>`).join("")
        : `<p class="tabela-vazia">Nenhum colaborador encontrado.</p>`;

    preencher("col-rodape", `${visiveis.length} de ${col.todos.length} colaboradores`);
}

function mostrarColaborador(id) {
    const c = col.todos.find((item) => item.id === id);
    const painel = document.getElementById("col-detalhe");
    if (!c || !painel) return;
    col.selecionado = id;
    document.querySelectorAll("#col-lista .item-lista").forEach((item) => {
        item.classList.toggle("ativo", Number(item.dataset.id) === id);
    });

    const situacao = c.situacao || "ATIVO";
    const endereco = [c.logradouro, c.bairro, [c.municipio, c.uf].filter(Boolean).join("/"), c.cep]
        .filter(Boolean).join(" · ");

    painel.innerHTML = `
        <div class="detalhe-conteudo">
            <div class="perfil">
                <div class="avatar grande c${c.id % 6}">${esc(iniciais(c.nome))}</div>
                <div class="dados">
                    <div class="linha">
                        <div>
                            <h2>${esc(c.nome)}</h2>
                            <p class="cargo">${esc(c.cargo)}</p>
                        </div>
                        <span class="etiqueta ${situacao}">${situacao === "DESLIGADO" ? "Desligado" : "Ativo"}</span>
                    </div>
                    <div class="empresa">${icone("empresa", "p")}${esc(col.nomesEmpresas[c.empresa_id] || "Empresa não encontrada")}</div>
                </div>
            </div>

            <div class="grade-n c2">
                <div class="bloco-info">
                    <h3>Dados pessoais</h3>
                    <dl>
                        <div><dt>CPF</dt><dd>${esc(formatarCPF(c.cpf))}</dd></div>
                        <div><dt>E-mail</dt><dd>${esc(c.email)}</dd></div>
                        ${c.data_nascimento ? `<div><dt>Nascimento</dt><dd>${dataBR(c.data_nascimento)}</dd></div>` : ""}
                        ${c.pis_pasep ? `<div><dt>PIS/PASEP</dt><dd>${esc(c.pis_pasep)}</dd></div>` : ""}
                    </dl>
                </div>
                <div class="bloco-info">
                    <h3>Vínculo</h3>
                    <dl>
                        <div><dt>Admissão</dt><dd>${dataBR(c.data_admissao)}</dd></div>
                        <div><dt>Tempo de empresa</dt><dd>${tempoDeEmpresa(c.data_admissao)}</dd></div>
                        <div><dt>Salário</dt><dd>${moeda(c.salario)}</dd></div>
                    </dl>
                </div>
            </div>

            ${endereco ? `
            <div class="bloco-info">
                <h3>Endereço</h3>
                <dl><div><dd>${esc(endereco)}</dd></div></dl>
            </div>` : ""}

            <div class="linha-acoes">
                <button type="button" class="btn-contorno btn-largo" data-ir="recibos">${icone("recibo")} Gerar Recibo</button>
                <button type="button" class="btn-perigo-contorno btn-largo" id="col-iniciar-rescisao"${situacao === "DESLIGADO" ? " disabled" : ""}>${icone("rescisao")} Iniciar Rescisão</button>
            </div>

            <div class="bloco-info reaproveitados">
                <h3>Dados reaproveitados nos processos</h3>
                <div class="linha">
                    <span class="rotulo azul">${icone("recibo", "p")} Recibo</span>
                    <div class="chips"><span class="chip">Nome</span><span class="chip">CPF</span><span class="chip">Cargo</span><span class="chip">Empresa</span></div>
                </div>
                <div class="linha">
                    <span class="rotulo vermelho">${icone("rescisao", "p")} Rescisão</span>
                    <div class="chips"><span class="chip vermelho">Nome</span><span class="chip vermelho">CPF</span><span class="chip vermelho">Admissão</span><span class="chip vermelho">Salário</span><span class="chip vermelho">Endereço</span></div>
                </div>
            </div>
        </div>`;

    const botaoRescisao = document.getElementById("col-iniciar-rescisao");
    if (botaoRescisao) botaoRescisao.addEventListener("click", () => iniciarRescisaoDe(c.id));
}

// abre "Nova rescisão" já com o colaborador escolhido
function iniciarRescisaoDe(colaboradorId) {
    irPara("rescisao");
    const nova = document.getElementById("resc-nova");
    if (nova) nova.click();
    let tentativas = 0;
    const escolher = setInterval(() => {
        const select = document.getElementById("resc-colaborador");
        tentativas += 1;
        if (select && select.querySelector(`option[value="${colaboradorId}"]`)) {
            select.value = String(colaboradorId);
            select.dispatchEvent(new Event("change", { bubbles: true }));
            clearInterval(escolher);
        } else if (tentativas > 30) {
            clearInterval(escolher);
        }
    }, 100);
}

function prepararColaboradores() {
    const lista = document.getElementById("col-lista");
    if (!lista) return;

    lista.addEventListener("click", (evento) => {
        const item = evento.target.closest(".item-lista");
        if (item) mostrarColaborador(Number(item.dataset.id));
    });

    document.getElementById("col-busca").addEventListener("input", (evento) => {
        col.busca = evento.target.value;
        desenharColaboradores();
    });

    document.getElementById("col-filtros").addEventListener("click", (evento) => {
        const pilula = evento.target.closest(".pilula");
        if (!pilula) return;
        document.querySelectorAll("#col-filtros .pilula").forEach((p) => p.classList.toggle("ativa", p === pilula));
        col.filtro = pilula.dataset.filtro;
        desenharColaboradores();
    });

    // novo colaborador
    const janela = document.getElementById("dlg-colaborador");
    const form = document.getElementById("form-colaborador");
    const erro = document.getElementById("nc-erro");

    document.getElementById("col-novo").addEventListener("click", async () => {
        if (!col.empresas.length) {
            try { col.empresas = await pegarJSON("/empresas"); } catch (e) { /* mostra a lista vazia */ }
        }
        const select = document.getElementById("nc-empresa");
        select.innerHTML = col.empresas.length
            ? col.empresas.map((e) => `<option value="${e.id}">${esc(e.nome_fantasia || e.razao_social)}</option>`).join("")
            : `<option value="">Cadastre uma empresa primeiro</option>`;
        form.reset();
        erro.hidden = true;
        janela.showModal();
    });

    document.getElementById("nc-cancelar").addEventListener("click", () => janela.close());

    form.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        const campos = form.elements;
        const dados = {
            nome: campos.nome.value.trim(),
            cpf: campos.cpf.value.replace(/\D/g, ""),
            email: campos.email.value.trim(),
            cargo: campos.cargo.value.trim(),
            empresa_id: Number(campos.empresa_id.value),
            salario: campos.salario.value ? Number(campos.salario.value) : 0,
            data_admissao: campos.data_admissao.value || null
        };
        if (dados.cpf.length !== 11) {
            erro.textContent = "O CPF precisa ter 11 números.";
            erro.hidden = false;
            return;
        }
        if (!dados.empresa_id) {
            erro.textContent = "Escolha a empresa. Se não houver nenhuma, cadastre em Empresa.";
            erro.hidden = false;
            return;
        }
        const botao = document.getElementById("nc-salvar");
        botao.disabled = true;
        try {
            const novo = await pegarJSON("/colaboradores/", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(dados)
            });
            janela.close();
            aviso("Colaborador cadastrado.");
            col.selecionado = novo.id;
            await carregarColaboradores();
        } catch (e) {
            erro.textContent = "Não foi possível cadastrar: " + e.message;
            erro.hidden = false;
        } finally {
            botao.disabled = false;
        }
    });
}


// ================================
// HISTÓRICO (números do topo)
// A tabela e os filtros ficam no rescisoes.js.
// ================================

async function carregarResumoHistorico() {
    try {
        const r = await pegarJSON("/historico/resumo");
        preencher("h-pendentes", r.pendentes);
        preencher("h-gerados", r.gerados);
        preencher("h-enviados", r.enviados);
        preencher("h-erro", r.com_erro);
        preencher("h-total", r.total);
    } catch (erro) {
        console.error("Erro ao carregar o resumo do histórico:", erro);
    }
}


prepararColaboradores();
carregarDashboard().catch(registrarErro);



// ================================
// ELEMENTOS DA EMPRESA
// ================================

const empresaForm = document.getElementById("empresa-form");

const btnEmpresaSubmit =
    document.getElementById("btn-empresa-submit");

const btnCancelarEdicao =
    document.getElementById("btn-cancelar-edicao");

const listaEmpresas =
    document.getElementById("lista-empresas");


let empresaEditandoId = null;


// ================================
// PEGAR DADOS DO FORMULÁRIO
// ================================

function pegarDadosEmpresa() {

    return {

        razao_social:
            empresaForm.elements["razao_social"].value,

        nome_fantasia:
            empresaForm.elements["nome_fantasia"].value,

        cnpj:
            empresaForm.elements["cnpj"].value,

        email:
            empresaForm.elements["email"].value,

        telefone:
            empresaForm.elements["telefone"].value,

        cep:
            empresaForm.elements["cep"].value,

        logradouro:
            empresaForm.elements["logradouro"].value,

        numero:
            empresaForm.elements["numero"].value,

        complemento:
            empresaForm.elements["complemento"].value,

        bairro:
            empresaForm.elements["bairro"].value,

        cidade:
            empresaForm.elements["cidade"].value,

        estado:
            empresaForm.elements["estado"].value,

        representante_legal:
            empresaForm.elements["representante_legal"].value

    };

}


// ================================
// CADASTRAR / EDITAR EMPRESA
// ================================

empresaForm.addEventListener("submit", async (event) => {

    event.preventDefault();

    const dadosEmpresa = pegarDadosEmpresa();

    try {

        if (empresaEditandoId !== null) {

            const resposta = await fetch(
                `/empresas/${empresaEditandoId}`,
                {
                    method: "PUT",

                    headers: {
                        "Content-Type": "application/json"
                    },

                    body: JSON.stringify(dadosEmpresa)
                }
            );

            if (!resposta.ok) {
                throw new Error(
                    "Não foi possível atualizar a empresa."
                );
            }

            alert("Empresa atualizada com sucesso!");

        } else {

            const resposta = await fetch(
                "/empresas",
                {
                    method: "POST",

                    headers: {
                        "Content-Type": "application/json"
                    },

                    body: JSON.stringify(dadosEmpresa)
                }
            );

            if (!resposta.ok) {
                throw new Error(
                    "Não foi possível cadastrar a empresa."
                );
            }

            alert("Empresa cadastrada com sucesso!");
        }


        empresaForm.reset();

        sairDoModoEdicao();

        await carregarEmpresas();


    } catch (erro) {

        console.error(
            "Erro ao salvar empresa:",
            erro
        );

        alert(
            "Erro ao salvar a empresa. " +
            "Verifique se o backend está funcionando."
        );
    }

});


// ================================
// LISTAGEM DE EMPRESAS
// ================================

async function carregarEmpresas() {

    try {

        const resposta = await fetch("/empresas");

        if (!resposta.ok) {
            throw new Error(
                "Não foi possível carregar as empresas."
            );
        }

        const empresas = await resposta.json();

        listaEmpresas.innerHTML = "";


        if (empresas.length === 0) {

            listaEmpresas.innerHTML = `
                <p>Nenhuma empresa cadastrada.</p>
            `;

            return;
        }


        empresas.forEach((empresa) => {

            const empresaCard =
                document.createElement("div");

            empresaCard.classList.add("empresa-item");


            empresaCard.innerHTML = `

                <div class="empresa-resumo">

                    <div class="empresa-info-principal">

                        <h3>
                            ${empresa.razao_social}
                        </h3>

                        <p>
                            ${empresa.nome_fantasia}
                        </p>

                        <p>
                            <strong>CNPJ:</strong>
                            ${empresa.cnpj}
                        </p>

                    </div>


                    <div class="empresa-contatos">

                        <p>
                            <strong>E-mail:</strong>
                            ${empresa.email}
                        </p>

                        <p>
                            <strong>Telefone:</strong>
                            ${empresa.telefone}
                        </p>

                    </div>

                </div>


                <button
                    type="button"
                    class="btn-detalhes"
                    onclick="mostrarDetalhesEmpresa(${empresa.id}, this)"
                >
                    Ver detalhes
                </button>


                <div
                    class="empresa-detalhes"
                    id="detalhes-empresa-${empresa.id}"
                    style="display: none;"
                >

                    <div class="detalhes-secao">

                        <h4>Dados da empresa</h4>

                        <div class="detalhes-grid">

                            <p>
                                <strong>Razão Social:</strong><br>
                                ${empresa.razao_social || "-"}
                            </p>

                            <p>
                                <strong>Nome Fantasia:</strong><br>
                                ${empresa.nome_fantasia || "-"}
                            </p>

                            <p>
                                <strong>CNPJ:</strong><br>
                                ${empresa.cnpj || "-"}
                            </p>

                            <p>
                                <strong>E-mail:</strong><br>
                                ${empresa.email || "-"}
                            </p>

                            <p>
                                <strong>Telefone:</strong><br>
                                ${empresa.telefone || "-"}
                            </p>

                        </div>

                    </div>


                    <div class="detalhes-secao">

                        <h4>Endereço</h4>

                        <div class="detalhes-grid">

                            <p>
                                <strong>CEP:</strong><br>
                                ${empresa.cep || "-"}
                            </p>

                            <p>
                                <strong>Logradouro:</strong><br>
                                ${empresa.logradouro || "-"}
                            </p>

                            <p>
                                <strong>Número:</strong><br>
                                ${empresa.numero || "-"}
                            </p>

                            <p>
                                <strong>Complemento:</strong><br>
                                ${empresa.complemento || "-"}
                            </p>

                            <p>
                                <strong>Bairro:</strong><br>
                                ${empresa.bairro || "-"}
                            </p>

                            <p>
                                <strong>Cidade:</strong><br>
                                ${empresa.cidade || "-"}
                            </p>

                            <p>
                                <strong>Estado:</strong><br>
                                ${empresa.estado || "-"}
                            </p>

                        </div>

                    </div>


                    <div class="detalhes-secao">

                        <h4>Representante Legal</h4>

                        <p>
                            ${empresa.representante_legal || "-"}
                        </p>

                    </div>


                    <div class="empresa-acoes">

                        <button
                            type="button"
                            class="btn-primary"
                            onclick="editarEmpresa(${empresa.id})"
                        >
                            Editar
                        </button>

                        <button
                            type="button"
                            class="btn-excluir"
                            onclick="excluirEmpresa(${empresa.id})"
                        >
                            Excluir
                        </button>

                    </div>

                </div>

            `;


            listaEmpresas.appendChild(empresaCard);

        });


    } catch (erro) {

        console.error(
            "Erro ao carregar empresas:",
            erro
        );

        listaEmpresas.innerHTML = `
            <p>
                Erro ao carregar as empresas.
            </p>
        `;
    }

}


// ================================
// MOSTRAR / ESCONDER DETALHES
// ================================

function mostrarDetalhesEmpresa(empresaId, botao) {

    const detalhes =
        document.getElementById(
            `detalhes-empresa-${empresaId}`
        );


    if (!detalhes) {
        return;
    }


    if (detalhes.style.display === "none") {

        detalhes.style.display = "block";

        botao.textContent = "Ocultar detalhes";

    } else {

        detalhes.style.display = "none";

        botao.textContent = "Ver detalhes";
    }

}


// ================================
// EDITAR EMPRESA
// ================================

async function editarEmpresa(empresaId) {

    try {

        const resposta = await fetch(
            `/empresas/${empresaId}`
        );

        if (!resposta.ok) {

            throw new Error(
                "Não foi possível carregar os dados da empresa."
            );
        }


        const empresa =
            await resposta.json();


        empresaEditandoId = empresa.id;


        empresaForm.elements["razao_social"].value =
            empresa.razao_social ?? "";

        empresaForm.elements["nome_fantasia"].value =
            empresa.nome_fantasia ?? "";

        empresaForm.elements["cnpj"].value =
            empresa.cnpj ?? "";

        empresaForm.elements["email"].value =
            empresa.email ?? "";

        empresaForm.elements["telefone"].value =
            empresa.telefone ?? "";

        empresaForm.elements["cep"].value =
            empresa.cep ?? "";

        empresaForm.elements["logradouro"].value =
            empresa.logradouro ?? "";

        empresaForm.elements["numero"].value =
            empresa.numero ?? "";

        empresaForm.elements["complemento"].value =
            empresa.complemento ?? "";

        empresaForm.elements["bairro"].value =
            empresa.bairro ?? "";

        empresaForm.elements["cidade"].value =
            empresa.cidade ?? "";

        empresaForm.elements["estado"].value =
            empresa.estado ?? "";

        empresaForm.elements["representante_legal"].value =
            empresa.representante_legal ?? "";


        btnEmpresaSubmit.textContent =
            "Salvar Alterações";


        btnCancelarEdicao.style.display =
            "inline-block";


        empresaForm.scrollIntoView({
            behavior: "smooth",
            block: "start"
        });


    } catch (erro) {

        console.error(
            "Erro ao editar empresa:",
            erro
        );

        alert(
            "Erro ao carregar os dados da empresa."
        );
    }

}


// ================================
// CANCELAR EDIÇÃO
// ================================

btnCancelarEdicao.addEventListener(
    "click",
    () => {

        empresaForm.reset();

        sairDoModoEdicao();

    }
);


function sairDoModoEdicao() {

    empresaEditandoId = null;

    btnEmpresaSubmit.textContent =
        "Cadastrar Empresa";

    btnCancelarEdicao.style.display =
        "none";

}


// ================================
// EXCLUIR EMPRESA
// ================================

async function excluirEmpresa(empresaId) {

    const confirmar = confirm(
        "Tem certeza que deseja excluir esta empresa?"
    );


    if (!confirmar) {
        return;
    }


    try {

        const resposta = await fetch(
            `/empresas/${empresaId}`,
            {
                method: "DELETE"
            }
        );


        if (!resposta.ok) {

            throw new Error(
                "Não foi possível excluir a empresa."
            );
        }


        alert(
            "Empresa excluída com sucesso!"
        );


        await carregarEmpresas();


    } catch (erro) {

        console.error(
            "Erro ao excluir empresa:",
            erro
        );


        alert(
            "Erro ao excluir a empresa."
        );
    }

}