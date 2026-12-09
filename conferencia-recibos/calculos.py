"""Cálculos da folha: INSS, IRRF e FGTS (tabelas vigentes em 2026).

Ajuste as tabelas abaixo quando houver nova publicação oficial.
"""
from decimal import Decimal, ROUND_HALF_UP

D = Decimal
CENT = D("0.01")


def r2(v) -> Decimal:
    return D(v).quantize(CENT, rounding=ROUND_HALF_UP)


# INSS 2026 — progressivo por faixa (Portaria Interministerial MPS/MF 2026)
TABELA_INSS = [
    (D("1621.00"), D("0.075")),
    (D("2902.84"), D("0.09")),
    (D("4354.27"), D("0.12")),
    (D("8475.55"), D("0.14")),
]
TETO_INSS = TABELA_INSS[-1][0]

# IRRF mensal — (limite superior da base, alíquota, parcela a deduzir)
TABELA_IRRF = [
    (D("2428.80"), D("0"), D("0")),
    (D("2826.65"), D("0.075"), D("182.16")),
    (D("3751.05"), D("0.15"), D("394.16")),
    (D("4664.68"), D("0.225"), D("675.49")),
    (None, D("0.275"), D("908.73")),
]
DEDUCAO_DEPENDENTE = D("189.59")
DESCONTO_SIMPLIFICADO = D("607.20")

# Redução do IRRF a partir de 2026 (Lei 15.270/2025)
REDUCAO_ISENCAO_ATE = D("5000.00")        # rendimentos até aqui: imposto zerado
REDUCAO_ATE = D("7350.00")                 # acima disso não há redução
REDUCAO_CONSTANTE = D("978.62")
REDUCAO_FATOR = D("0.133145")

ALIQUOTA_FGTS = D("0.08")


def calcular_inss(base) -> Decimal:
    base = min(D(base), TETO_INSS)
    total, anterior = D("0"), D("0")
    for limite, aliquota in TABELA_INSS:
        if base <= anterior:
            break
        faixa = min(base, limite) - anterior
        total += faixa * aliquota
        anterior = limite
    return r2(total)


def faixa_irrf(base) -> tuple[Decimal, Decimal]:
    base = D(base)
    for limite, aliquota, deduzir in TABELA_IRRF:
        if limite is None or base <= limite:
            return aliquota, deduzir
    return TABELA_IRRF[-1][1], TABELA_IRRF[-1][2]


def calcular_irrf(rendimentos, inss, dependentes=0) -> dict:
    """Retorna dict com base, alíquota, imposto antes da redução, redução e valor final."""
    rendimentos = D(rendimentos)
    deducoes_legais = D(inss) + DEDUCAO_DEPENDENTE * int(dependentes or 0)
    deducao = max(deducoes_legais, DESCONTO_SIMPLIFICADO)
    base = r2(max(rendimentos - deducao, D("0")))
    aliquota, deduzir = faixa_irrf(base)
    imposto = r2(max(base * aliquota - deduzir, D("0")))

    if rendimentos <= REDUCAO_ISENCAO_ATE:
        reducao = imposto
    elif rendimentos <= REDUCAO_ATE:
        reducao = r2(max(REDUCAO_CONSTANTE - REDUCAO_FATOR * rendimentos, D("0")))
    else:
        reducao = D("0")
    valor = r2(max(imposto - reducao, D("0")))
    return {
        "base": base,
        "aliquota": aliquota,
        "simplificado": deducao == DESCONTO_SIMPLIFICADO and DESCONTO_SIMPLIFICADO > deducoes_legais,
        "imposto": imposto,
        "reducao": min(reducao, imposto),
        "valor": valor,
    }


def _num(v) -> Decimal:
    if v in (None, ""):
        return D("0")
    return D(str(v))


def calcular_recibo(dados: dict) -> dict:
    """Recebe os campos do recibo e devolve linhas e totais prontos para exibir."""
    salario = _num(dados.get("salario_base"))
    horas = _num(dados.get("horas_extras"))
    adicionais = _num(dados.get("adicionais"))
    outros_prov = _num(dados.get("outros_proventos"))
    vt = _num(dados.get("vale_transporte"))
    outros_desc = _num(dados.get("outros_descontos"))
    dependentes = int(dados.get("dependentes") or 0)

    bruto = salario + horas + adicionais + outros_prov
    inss_calc = calcular_inss(bruto)
    inss_inf = dados.get("inss_informado")
    inss = r2(_num(inss_inf)) if inss_inf not in (None, "") else inss_calc

    irrf_info = calcular_irrf(bruto, inss, dependentes)
    irrf_inf = dados.get("irrf_informado")
    irrf = r2(_num(irrf_inf)) if irrf_inf not in (None, "") else irrf_info["valor"]

    fgts = r2(bruto * ALIQUOTA_FGTS)
    base_inss = min(bruto, TETO_INSS)

    def pct(v):
        return f"{(v * 100):.2f}".replace(".", ",").rstrip("0").rstrip(",") + "%"

    linhas = []
    if salario:
        linhas.append({"cod": "001", "descricao": "Salário base", "referencia": "30,00", "vencimento": r2(salario), "desconto": None})
    if horas:
        linhas.append({"cod": "002", "descricao": "Horas extras", "referencia": "", "vencimento": r2(horas), "desconto": None})
    if adicionais:
        linhas.append({"cod": "003", "descricao": "Adicionais", "referencia": "", "vencimento": r2(adicionais), "desconto": None})
    if outros_prov:
        linhas.append({"cod": "004", "descricao": "Outros proventos", "referencia": "", "vencimento": r2(outros_prov), "desconto": None})
    if inss:
        ref = pct(inss / bruto) if bruto else ""
        linhas.append({"cod": "101", "descricao": "INSS", "referencia": ref, "vencimento": None, "desconto": inss})
    if irrf:
        linhas.append({"cod": "102", "descricao": "IRRF", "referencia": pct(irrf_info["aliquota"]), "vencimento": None, "desconto": irrf})
    if vt:
        linhas.append({"cod": "103", "descricao": "Vale-transporte", "referencia": "", "vencimento": None, "desconto": r2(vt)})
    if outros_desc:
        linhas.append({"cod": "104", "descricao": "Outros descontos", "referencia": "", "vencimento": None, "desconto": r2(outros_desc)})

    total_venc = r2(bruto)
    total_desc = r2(inss + irrf + vt + outros_desc)
    faixa = "Isento" if irrf_info["aliquota"] == 0 or irrf == 0 else pct(irrf_info["aliquota"])

    return {
        "linhas": linhas,
        "total_vencimentos": total_venc,
        "total_descontos": total_desc,
        "liquido": r2(total_venc - total_desc),
        "inss_calculado": inss_calc,
        "irrf_calculado": irrf_info["valor"],
        "salario_base": r2(salario),
        "base_inss": r2(base_inss),
        "base_fgts": r2(bruto),
        "fgts": fgts,
        "base_irrf": irrf_info["base"],
        "faixa_irrf": faixa,
    }
