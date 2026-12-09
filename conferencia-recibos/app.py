"""Conferência de recibos de pagamento — aplicação Flask."""
import io
import re
import unicodedata

from flask import Flask, abort, jsonify, render_template, request, send_file

from calculos import calcular_recibo
from db import agora, conectar, iniciar_banco
from modelo_recibo import montar, para_pdf, para_svg

app = Flask(__name__)

STATUS = {
    "pendente": "Pendente",
    "em_conferencia": "Em conferência",
    "gerado": "Gerado",
    "enviado": "Enviado",
    "erro": "Com erro",
}
CAMPOS = {
    "salario_base": "Salário base",
    "horas_extras": "Horas extras",
    "adicionais": "Adicionais",
    "outros_proventos": "Outros proventos",
    "dependentes": "Dependentes (IRRF)",
    "vale_transporte": "Vale-transporte",
    "outros_descontos": "Outros descontos",
    "inss_informado": "INSS informado",
    "irrf_informado": "IRRF informado",
    "observacoes": "Observações",
}
EDITAVEL = {"pendente", "em_conferencia"}


# ---------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------
def erro(msg, code=400):
    return jsonify({"erro": msg}), code


def responsavel():
    dados = request.get_json(silent=True) or {}
    return (dados.get("responsavel") or request.headers.get("X-Responsavel") or "").strip() or "não informado"


def registrar(con, recibo_id, acao, detalhe=""):
    con.execute(
        "INSERT INTO historico (recibo_id, data, responsavel, acao, detalhe) VALUES (?,?,?,?,?)",
        (recibo_id, agora(), responsavel(), acao, detalhe),
    )


def mascarar_cpf(cpf: str) -> str:
    d = re.sub(r"\D", "", cpf or "")
    return f"***.{d[3:6]}.{d[6:9]}-**" if len(d) == 11 else cpf


def num(v, inteiro=False):
    if v in (None, ""):
        return None
    try:
        return int(float(v)) if inteiro else round(float(str(v).replace(",", ".")), 2)
    except ValueError:
        raise ValueError("valor inválido")


def buscar_recibo(con, rid):
    r = con.execute(
        """SELECT r.*, c.nome AS colaborador_nome, c.cpf, c.cargo, c.cbo, c.codigo, c.email,
                  e.nome AS empresa_nome, e.cnpj AS empresa_cnpj, e.endereco AS empresa_endereco
           FROM recibos r JOIN colaboradores c ON c.id = r.colaborador_id
           JOIN empresas e ON e.id = c.empresa_id WHERE r.id = ?""",
        (rid,),
    ).fetchone()
    if not r:
        abort(404)
    return dict(r)


def serializar_calc(calc):
    def conv(v):
        if isinstance(v, list):
            return [conv(i) for i in v]
        if isinstance(v, dict):
            return {k: conv(x) for k, x in v.items()}
        if v is None or isinstance(v, (str, int, bool)):
            return v
        return float(v)
    return conv(calc)


def recibo_completo(con, rid):
    r = buscar_recibo(con, rid)
    calc = calcular_recibo(r)
    r["status_label"] = STATUS[r["status"]]
    r["cpf_mascarado"] = mascarar_cpf(r["cpf"])
    r["calc"] = serializar_calc(calc)
    r["svg"] = para_svg(montar(r, calc))
    r["historico"] = [dict(h) for h in con.execute(
        "SELECT * FROM historico WHERE recibo_id = ? ORDER BY id DESC", (rid,))]
    r["envios"] = [dict(e) for e in con.execute(
        "SELECT * FROM envios WHERE recibo_id = ? ORDER BY id DESC", (rid,))]
    return r


def atualizar_liquido(con, rid):
    r = buscar_recibo(con, rid)
    liquido = float(calcular_recibo(r)["liquido"])
    con.execute("UPDATE recibos SET liquido = ?, atualizado_em = ? WHERE id = ?", (liquido, agora(), rid))


def mudar_status(con, rid, novo):
    con.execute("UPDATE recibos SET status = ?, atualizado_em = ? WHERE id = ?", (novo, agora(), rid))


# ---------------------------------------------------------------------------
# páginas
# ---------------------------------------------------------------------------
@app.get("/")
def index():
    return render_template("index.html")


@app.get("/cadastros")
def cadastros():
    return render_template("cadastros.html")


# ---------------------------------------------------------------------------
# API — recibos
# ---------------------------------------------------------------------------
@app.get("/api/resumo")
def resumo():
    con = conectar()
    contagem = {k: 0 for k in STATUS}
    for row in con.execute("SELECT status, COUNT(*) n FROM recibos GROUP BY status"):
        contagem[row["status"]] = row["n"]
    con.close()
    return jsonify(contagem)


@app.get("/api/recibos")
def listar_recibos():
    q = (request.args.get("q") or "").strip()
    status = request.args.get("status") or ""
    sql = """SELECT r.id, r.competencia, r.status, r.liquido, r.atualizado_em, c.nome, c.cpf, e.nome AS empresa
             FROM recibos r JOIN colaboradores c ON c.id = r.colaborador_id
             JOIN empresas e ON e.id = c.empresa_id WHERE 1=1"""
    params = []
    if status:
        sql += " AND r.status = ?"
        params.append(status)
    sql += " ORDER BY r.id DESC"
    con = conectar()
    linhas = [dict(r) for r in con.execute(sql, params)]
    con.close()
    if q:
        alvo = _normalizar(q)
        digitos = re.sub(r"\D", "", q)
        linhas = [l for l in linhas
                  if alvo in _normalizar(l["nome"]) or (digitos and digitos in re.sub(r"\D", "", l["cpf"]))]
    for l in linhas:
        l["status_label"] = STATUS[l["status"]]
        l.pop("cpf")
    return jsonify(linhas)


def _normalizar(s):
    return "".join(ch for ch in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(ch) != "Mn")


@app.post("/api/recibos")
def criar_recibo():
    dados = request.get_json(force=True)
    competencia = dados.get("competencia") or ""
    if not re.fullmatch(r"\d{4}-\d{2}", competencia):
        return erro("Informe a competência.")
    con = conectar()
    col = con.execute("SELECT * FROM colaboradores WHERE id = ? AND ativo = 1",
                      (dados.get("colaborador_id"),)).fetchone()
    if not col:
        con.close()
        return erro("Selecione um colaborador.")
    existe = con.execute("SELECT id FROM recibos WHERE colaborador_id = ? AND competencia = ?",
                         (col["id"], competencia)).fetchone()
    if existe:
        con.close()
        return erro(f"Já existe o recibo nº {existe['id']} para este colaborador nessa competência.", 409)
    t = agora()
    cur = con.execute(
        """INSERT INTO recibos (colaborador_id, competencia, salario_base, dependentes, vale_transporte,
           criado_em, atualizado_em) VALUES (?,?,?,?,?,?,?)""",
        (col["id"], competencia, col["salario_base"], col["dependentes"], col["vale_transporte"], t, t),
    )
    rid = cur.lastrowid
    atualizar_liquido(con, rid)
    registrar(con, rid, "Recibo criado", "Dados carregados do cadastro do colaborador.")
    con.commit()
    r = recibo_completo(con, rid)
    con.close()
    return jsonify(r), 201


@app.get("/api/recibos/<int:rid>")
def obter_recibo(rid):
    con = conectar()
    r = recibo_completo(con, rid)
    con.close()
    return jsonify(r)


@app.delete("/api/recibos/<int:rid>")
def excluir_recibo(rid):
    con = conectar()
    r = buscar_recibo(con, rid)
    if r["status"] != "pendente":
        con.close()
        return erro("Só é possível excluir recibos pendentes.")
    con.execute("DELETE FROM historico WHERE recibo_id = ?", (rid,))
    con.execute("DELETE FROM envios WHERE recibo_id = ?", (rid,))
    con.execute("DELETE FROM recibos WHERE id = ?", (rid,))
    con.commit()
    con.close()
    return jsonify({"ok": True})


def _ler_campos(dados):
    novos = {}
    for campo in CAMPOS:
        if campo not in dados:
            continue
        v = dados[campo]
        if campo == "observacoes":
            novos[campo] = (v or "").strip()
        elif campo == "dependentes":
            novos[campo] = num(v, inteiro=True) or 0
        elif campo in ("inss_informado", "irrf_informado"):
            novos[campo] = num(v)
        else:
            novos[campo] = num(v) or 0
        if isinstance(novos[campo], (int, float)) and novos[campo] < 0:
            raise ValueError(f"{CAMPOS[campo]} não pode ser negativo.")
    return novos


@app.post("/api/calcular")
def calcular():
    """Pré-visualização ao vivo (não grava nada)."""
    dados = request.get_json(force=True)
    con = conectar()
    r = buscar_recibo(con, dados.get("recibo_id"))
    con.close()
    try:
        r.update(_ler_campos(dados.get("campos") or {}))
    except ValueError as e:
        return erro(str(e))
    calc = calcular_recibo(r)
    return jsonify({"calc": serializar_calc(calc), "svg": para_svg(montar(r, calc))})


@app.put("/api/recibos/<int:rid>")
def salvar_correcoes(rid):
    dados = request.get_json(force=True)
    con = conectar()
    r = buscar_recibo(con, rid)
    if r["status"] not in EDITAVEL:
        con.close()
        return erro("Este recibo não pode mais ser alterado.")
    try:
        novos = _ler_campos(dados.get("campos") or {})
    except ValueError as e:
        con.close()
        return erro(str(e))
    mudancas = []
    for campo, valor in novos.items():
        antigo = r[campo]
        if _igual(antigo, valor):
            continue
        mudancas.append(f"{CAMPOS[campo]}: {_fmt(antigo)} → {_fmt(valor)}")
    if not mudancas:
        out = recibo_completo(con, rid)
        con.close()
        return jsonify(out)
    sets = ", ".join(f"{c} = ?" for c in novos)
    con.execute(f"UPDATE recibos SET {sets} WHERE id = ?", (*novos.values(), rid))
    atualizar_liquido(con, rid)
    registrar(con, rid, "Correções salvas", "; ".join(mudancas))
    con.commit()
    out = recibo_completo(con, rid)
    con.close()
    return jsonify(out)


def _igual(a, b):
    if isinstance(a, str) or isinstance(b, str):
        return (a or "") == (b or "")
    if a is None or b is None:
        return a is None and b is None
    return round(float(a), 2) == round(float(b), 2)


def _fmt(v):
    if v in (None, ""):
        return "—"
    if isinstance(v, float):
        return f"{v:.2f}".replace(".", ",")
    return str(v)


def _transicao(rid, de, para, acao, detalhe=""):
    con = conectar()
    r = buscar_recibo(con, rid)
    if r["status"] not in de:
        con.close()
        return erro(f"Ação não permitida com o recibo em “{STATUS[r['status']]}”.")
    mudar_status(con, rid, para)
    registrar(con, rid, acao, detalhe)
    con.commit()
    out = recibo_completo(con, rid)
    con.close()
    return jsonify(out)


@app.post("/api/recibos/<int:rid>/iniciar")
def iniciar_conferencia(rid):
    return _transicao(rid, {"pendente"}, "em_conferencia", "Conferência iniciada")


@app.post("/api/recibos/<int:rid>/confirmar")
def confirmar(rid):
    dados = request.get_json(force=True)
    if not dados.get("conferido"):
        return erro("Marque “Conferi todos os dados deste recibo” para continuar.")
    return _transicao(rid, {"em_conferencia"}, "gerado", "Conferência confirmada e PDF gerado")


@app.post("/api/recibos/<int:rid>/reabrir")
def reabrir(rid):
    motivo = (request.get_json(force=True).get("motivo") or "").strip()
    return _transicao(rid, {"em_conferencia", "gerado", "erro"}, "pendente", "Recibo reaberto para correção", motivo)


@app.post("/api/recibos/<int:rid>/envio")
def registrar_envio(rid):
    dados = request.get_json(force=True)
    canal = (dados.get("canal") or "").strip()
    if not canal:
        return erro("Informe o canal de envio.")
    sucesso = bool(dados.get("sucesso"))
    obs = (dados.get("observacao") or "").strip()
    con = conectar()
    r = buscar_recibo(con, rid)
    if r["status"] not in {"gerado", "erro"}:
        con.close()
        return erro("O recibo precisa estar gerado para registrar o envio.")
    con.execute("INSERT INTO envios (recibo_id, data, responsavel, canal, sucesso, observacao) VALUES (?,?,?,?,?,?)",
                (rid, agora(), responsavel(), canal, int(sucesso), obs))
    mudar_status(con, rid, "enviado" if sucesso else "erro")
    detalhe = f"Canal: {canal}" + (f" — {obs}" if obs else "")
    registrar(con, rid, "Envio registrado" if sucesso else "Falha no envio", detalhe)
    con.commit()
    out = recibo_completo(con, rid)
    con.close()
    return jsonify(out)


@app.get("/api/recibos/<int:rid>/pdf")
def baixar_pdf(rid):
    con = conectar()
    r = buscar_recibo(con, rid)
    if r["status"] not in {"gerado", "enviado", "erro"}:
        con.close()
        return erro("Confirme a conferência antes de baixar o PDF.")
    buf = io.BytesIO()
    para_pdf(montar(r, calcular_recibo(r)), buf)
    registrar(con, rid, "PDF baixado")
    con.commit()
    con.close()
    buf.seek(0)
    nome = re.sub(r"[^A-Za-z0-9]+", "_", _normalizar(r["colaborador_nome"])).strip("_")
    return send_file(buf, mimetype="application/pdf", as_attachment=True,
                     download_name=f"recibo_{r['competencia']}_{nome}.pdf")


# ---------------------------------------------------------------------------
# API — cadastros
# ---------------------------------------------------------------------------
@app.get("/api/empresas")
def listar_empresas():
    con = conectar()
    out = [dict(r) for r in con.execute("SELECT * FROM empresas ORDER BY nome")]
    con.close()
    return jsonify(out)


@app.post("/api/empresas")
@app.put("/api/empresas/<int:eid>")
def salvar_empresa(eid=None):
    d = request.get_json(force=True)
    nome, cnpj = (d.get("nome") or "").strip(), (d.get("cnpj") or "").strip()
    if not nome or not cnpj:
        return erro("Nome e CNPJ são obrigatórios.")
    con = conectar()
    if eid:
        con.execute("UPDATE empresas SET nome=?, cnpj=?, endereco=? WHERE id=?",
                    (nome, cnpj, (d.get("endereco") or "").strip(), eid))
    else:
        eid = con.execute("INSERT INTO empresas (nome, cnpj, endereco) VALUES (?,?,?)",
                          (nome, cnpj, (d.get("endereco") or "").strip())).lastrowid
    con.commit()
    con.close()
    return jsonify({"id": eid})


@app.get("/api/colaboradores")
def listar_colaboradores():
    con = conectar()
    out = [dict(r) for r in con.execute(
        """SELECT c.*, e.nome AS empresa FROM colaboradores c JOIN empresas e ON e.id = c.empresa_id
           ORDER BY c.ativo DESC, c.nome""")]
    con.close()
    return jsonify(out)


@app.post("/api/colaboradores")
@app.put("/api/colaboradores/<int:cid>")
def salvar_colaborador(cid=None):
    d = request.get_json(force=True)
    try:
        valores = (
            int(d.get("empresa_id") or 0),
            (d.get("codigo") or "").strip(),
            (d.get("nome") or "").strip(),
            (d.get("cpf") or "").strip(),
            (d.get("cargo") or "").strip(),
            (d.get("cbo") or "").strip(),
            (d.get("email") or "").strip(),
            num(d.get("salario_base")) or 0,
            num(d.get("dependentes"), inteiro=True) or 0,
            num(d.get("vale_transporte")) or 0,
            1 if d.get("ativo", True) else 0,
        )
    except ValueError:
        return erro("Verifique os valores numéricos.")
    if not valores[0] or not valores[2] or not valores[3]:
        return erro("Empresa, nome e CPF são obrigatórios.")
    con = conectar()
    if cid:
        con.execute("""UPDATE colaboradores SET empresa_id=?, codigo=?, nome=?, cpf=?, cargo=?, cbo=?, email=?,
                       salario_base=?, dependentes=?, vale_transporte=?, ativo=? WHERE id=?""", (*valores, cid))
    else:
        cid = con.execute("""INSERT INTO colaboradores (empresa_id, codigo, nome, cpf, cargo, cbo, email,
                             salario_base, dependentes, vale_transporte, ativo) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                          valores).lastrowid
    con.commit()
    con.close()
    return jsonify({"id": cid})


iniciar_banco()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
