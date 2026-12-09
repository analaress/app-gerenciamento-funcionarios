"""Valores conferidos com os recibos de exemplo (tabelas 2026)."""
import os
import sys
import tempfile
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ["RECIBOS_DB"] = os.path.join(tempfile.mkdtemp(), "teste.db")

from calculos import calcular_recibo  # noqa: E402


def test_salario_5400_sem_dependentes():
    r = calcular_recibo({"salario_base": 5400})
    assert r["inss_calculado"] == D("557.51")
    assert r["irrf_calculado"] == D("149.65")
    assert r["liquido"] == D("4692.84")
    assert r["fgts"] == D("432.00")


def test_salario_9200_dois_dependentes_teto_inss():
    r = calcular_recibo({"salario_base": 9200, "dependentes": 2})
    assert r["inss_calculado"] == D("988.09")
    assert r["irrf_calculado"] == D("1245.27")
    assert r["liquido"] == D("6966.64")


def test_proventos_e_descontos_extras():
    r = calcular_recibo({"salario_base": 5400, "horas_extras": 30, "outros_proventos": 1800,
                         "dependentes": 2, "vale_transporte": 300, "outros_descontos": 120})
    assert r["total_vencimentos"] == D("7230.00")
    assert r["inss_calculado"] == D("813.71")
    assert r["irrf_calculado"] == D("735.50")
    assert r["total_descontos"] == D("1969.21")
    assert r["liquido"] == D("5260.79")


def test_isencao_ate_5000():
    r = calcular_recibo({"salario_base": 5000})
    assert r["irrf_calculado"] == D("0.00")
    assert r["faixa_irrf"] == "Isento"


def test_valores_informados_substituem_calculo():
    r = calcular_recibo({"salario_base": 5400, "inss_informado": 500, "irrf_informado": 100})
    assert r["total_descontos"] == D("600.00")


def test_fluxo_completo_api():
    import app as aplicacao

    c = aplicacao.app.test_client()
    h = {"X-Responsavel": "teste"}
    r = c.post("/api/recibos", json={"colaborador_id": 3, "competencia": "2026-07", "responsavel": "teste"}).get_json()
    rid = r["id"]
    assert r["status"] == "pendente"
    assert c.post("/api/recibos", json={"colaborador_id": 3, "competencia": "2026-07"}).status_code == 409

    r = c.put(f"/api/recibos/{rid}", json={"campos": {"horas_extras": "30"}, "responsavel": "teste"}).get_json()
    assert r["calc"]["total_vencimentos"] == 5430.0

    assert c.get(f"/api/recibos/{rid}/pdf").status_code == 400  # ainda não conferido
    c.post(f"/api/recibos/{rid}/iniciar", json={})
    assert c.post(f"/api/recibos/{rid}/confirmar", json={"conferido": False}).status_code == 400
    r = c.post(f"/api/recibos/{rid}/confirmar", json={"conferido": True}).get_json()
    assert r["status"] == "gerado"

    pdf = c.get(f"/api/recibos/{rid}/pdf", headers=h)
    assert pdf.status_code == 200 and pdf.data[:4] == b"%PDF"

    r = c.post(f"/api/recibos/{rid}/envio", json={"canal": "E-mail", "sucesso": False}).get_json()
    assert r["status"] == "erro"
    r = c.post(f"/api/recibos/{rid}/envio", json={"canal": "WhatsApp", "sucesso": True}).get_json()
    assert r["status"] == "enviado"
    assert c.put(f"/api/recibos/{rid}", json={"campos": {"horas_extras": "1"}}).status_code == 400
