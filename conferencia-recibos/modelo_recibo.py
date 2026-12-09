"""Modelo visual do recibo (layout clássico de planilha).

O layout é descrito uma única vez como uma lista de primitivas (retângulos,
linhas e textos) num sistema de coordenadas de 820 x 534 unidades, com origem
no canto superior esquerdo. A partir dessa lista geramos:
  * SVG  -> pré-visualização na tela
  * PDF  -> arquivo para download/envio (ReportLab)
Assim a tela e o PDF ficam sempre iguais.
"""
from decimal import Decimal
from html import escape

from reportlab.pdfbase.pdfmetrics import stringWidth

LARGURA, ALTURA = 820, 534

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]


def moeda(v) -> str:
    if v is None or v == "":
        return ""
    v = Decimal(str(v))
    s = f"{v:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def mes_extenso(competencia: str) -> str:
    """'2026-07' -> 'julho-26'"""
    ano, mes = competencia.split("-")
    return f"{MESES[int(mes) - 1]}-{ano[2:]}"


def _largura(texto, tamanho, negrito=False):
    return stringWidth(texto, "Helvetica-Bold" if negrito else "Helvetica", tamanho)


def _cortar(texto, tamanho, maximo, negrito=False):
    texto = texto or ""
    if _largura(texto, tamanho, negrito) <= maximo:
        return texto
    while texto and _largura(texto + "…", tamanho, negrito) > maximo:
        texto = texto[:-1]
    return texto + "…"


def _quebrar(texto, tamanho, maximo, linhas_max):
    palavras, linhas, atual = (texto or "").split(), [], ""
    for p in palavras:
        teste = f"{atual} {p}".strip()
        if _largura(teste, tamanho) <= maximo:
            atual = teste
        else:
            linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    if len(linhas) > linhas_max:
        linhas = linhas[:linhas_max]
        linhas[-1] = _cortar(linhas[-1] + " …", tamanho, maximo)
    return linhas


def montar(recibo: dict, calc: dict) -> list[dict]:
    """recibo: dados de empresa/colaborador/competência. calc: saída de calcular_recibo."""
    P = []

    def rect(x, y, w, h, fill=None, stroke=True, lw=0.8):
        P.append({"t": "rect", "x": x, "y": y, "w": w, "h": h, "fill": fill, "stroke": stroke, "lw": lw})

    def line(x1, y1, x2, y2, lw=0.8):
        P.append({"t": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "lw": lw})

    def text(x, y, s, size=7, bold=False, anchor="start", rot=0):
        P.append({"t": "text", "x": x, "y": y, "s": s, "size": size, "bold": bold, "anchor": anchor, "rot": rot})

    # ---- Bloco do empregador -------------------------------------------
    rect(0, 0, 715, 86)
    text(4, 15, "EMPREGADOR", 6.5)
    text(46, 42, "Nome", 6.5, anchor="end")
    text(46, 59, "Endereço", 6.5, anchor="end")
    text(46, 76, "CNPJ", 6.5, anchor="end")
    text(53, 42, _cortar(recibo.get("empresa_nome", ""), 8, 330), 8)
    text(53, 59, _cortar(recibo.get("empresa_endereco", ""), 8, 330), 8)
    text(53, 76, recibo.get("empresa_cnpj", ""), 8)
    text(694, 23, "Recibo de Pagamento de Salário", 14, bold=True, anchor="end")
    text(711, 67, mes_extenso(recibo["competencia"]), 11, bold=True, anchor="end")

    # ---- Bloco do funcionário ------------------------------------------
    rect(0, 96, 715, 41)
    text(4, 106, "CÓDIGO", 6.5)
    text(53, 106, "NOME DO FUNCIONÁRIO", 6.5)
    text(408, 106, "CBO", 6.5)
    text(486, 106, "FUNÇÃO", 6.5)
    text(4, 121, recibo.get("codigo", ""), 9.5)
    text(53, 121, _cortar(recibo.get("colaborador_nome", "").upper(), 9.5, 345), 9.5)
    text(408, 121, recibo.get("cbo", ""), 9.5)
    text(486, 121, _cortar((recibo.get("cargo") or "").upper(), 9.5, 225), 9.5)

    # ---- Tabela de lançamentos -----------------------------------------
    top, cab, corpo_fim, tot_fim, liq_fim, fim = 146, 167, 446, 476, 502, 534
    x_cod, x_desc, x_ref, x_venc, x_desc2, x_fim = 0, 50, 405, 484, 600, 715
    rect(x_cod, top, x_fim, fim - top)
    line(x_cod, cab, x_fim, cab)
    for x in (x_desc, x_ref, x_venc, x_desc2):
        line(x, top, x, corpo_fim)
    text(25, 162, "Cód.", 9, anchor="middle")
    text((x_desc + x_ref) / 2, 162, "Descrição", 9, anchor="middle")
    text((x_ref + x_venc) / 2, 162, "Referência", 9, anchor="middle")
    text((x_venc + x_desc2) / 2, 162, "Vencimentos", 9, anchor="middle")
    text((x_desc2 + x_fim) / 2, 162, "Descontos", 9, anchor="middle")

    y = cab + 14
    for item in calc["linhas"][:17]:
        text(25, y, item["cod"], 8, anchor="middle")
        text(x_desc + 4, y, _cortar(item["descricao"], 8, 345), 8)
        text(x_venc - 4, y, item.get("referencia") or "", 8, anchor="end")
        if item.get("vencimento") is not None:
            text(x_desc2 - 4, y, moeda(item["vencimento"]), 8, anchor="end")
        if item.get("desconto") is not None:
            text(x_fim - 4, y, moeda(item["desconto"]), 8, anchor="end")
        y += 15

    # ---- Mensagens / totais --------------------------------------------
    line(x_cod, corpo_fim, x_fim, corpo_fim)
    line(x_venc, corpo_fim, x_venc, liq_fim)
    line(x_desc2, corpo_fim, x_desc2, liq_fim)
    line(x_venc, tot_fim, x_fim, tot_fim)
    rect(x_desc2, tot_fim, x_fim - x_desc2, liq_fim - tot_fim, fill="#c0c0c0", stroke=False)
    line(x_desc2, tot_fim, x_desc2, liq_fim)
    text(4, 455, "MENSAGENS", 6.5)
    for i, ln in enumerate(_quebrar(recibo.get("observacoes", ""), 7.5, 470, 3)):
        text(4, 467 + i * 10, ln, 7.5)
    text((x_venc + x_desc2) / 2, 455, "Total dos Vencimentos", 6.5, anchor="middle")
    text((x_desc2 + x_fim) / 2, 455, "Total dos Descontos", 6.5, anchor="middle")
    text(x_desc2 - 4, 471, moeda(calc["total_vencimentos"]), 9.5, anchor="end")
    text(x_fim - 4, 471, moeda(calc["total_descontos"]), 9.5, anchor="end")
    text((x_venc + x_desc2) / 2, 492, "Líquido a Receber->", 7, bold=True, anchor="middle")
    text(x_fim - 4, 494, moeda(calc["liquido"]), 10.5, bold=True, anchor="end")

    # ---- Rodapé de bases -----------------------------------------------
    line(x_cod, liq_fim, x_fim, liq_fim)
    line(98, 512, 98, fim)
    text(70, 510, "Salário Base", 6.5, anchor="middle")
    text(137, 510, "Base Cálc. INSS", 6.5, anchor="middle")
    text(208, 510, "Base Cálc.FGTS", 6.5, anchor="middle")
    text(380, 510, "FGTS do Mês", 6.5, anchor="middle")
    text(560, 510, "Base Cálc. IRRF", 6.5, anchor="middle")
    text(690, 510, "Faixa IRRF", 6.5, anchor="middle")
    text(64, 528, moeda(calc["salario_base"]), 9, anchor="end")
    text(137, 528, moeda(calc["base_inss"]), 9, anchor="middle")
    text(208, 528, moeda(calc["base_fgts"]), 9, anchor="middle")
    text(380, 528, moeda(calc["fgts"]), 9, anchor="middle")
    text(560, 528, moeda(calc["base_irrf"]), 9, anchor="middle")
    text(690, 528, calc["faixa_irrf"], 9, anchor="middle")

    # ---- Faixa lateral de declaração e assinatura ------------------------
    rect(722, 0, 98, fim)
    text(736, 533 - 4, "DECLARO TER RECEBIDO A IMPORTÂNCIA LÍQUIDA DISCRIMINADA NESTE RECIBO.",
         8.6, rot=-90)
    line(783, 28, 783, fim)
    line(783, 342, 820, 342, lw=0.4)
    text(800, 265, "ASSINATURA DO FUNCIONÁRIO", 6.5, rot=-90)
    text(770, 445, "/", 9, anchor="middle")
    text(770, 490, "/", 9, anchor="middle")
    text(800, 455, "DATA", 6.5, rot=-90)
    return P


# ---------------------------------------------------------------------------
# Saída SVG
# ---------------------------------------------------------------------------
def para_svg(prims: list[dict]) -> str:
    m = 4
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-m} {-m} {LARGURA + 2*m} {ALTURA + 2*m}" '
           'class="recibo-svg" font-family="Helvetica, Arial, sans-serif">',
           f'<rect x="{-m}" y="{-m}" width="{LARGURA + 2*m}" height="{ALTURA + 2*m}" fill="#fff"/>']
    for p in prims:
        if p["t"] == "rect":
            fill = p["fill"] or "none"
            stroke = 'stroke="#000"' if p["stroke"] else 'stroke="none"'
            out.append(f'<rect x="{p["x"]}" y="{p["y"]}" width="{p["w"]}" height="{p["h"]}" '
                       f'fill="{fill}" {stroke} stroke-width="{p["lw"]}"/>')
        elif p["t"] == "line":
            out.append(f'<line x1="{p["x1"]}" y1="{p["y1"]}" x2="{p["x2"]}" y2="{p["y2"]}" '
                       f'stroke="#000" stroke-width="{p["lw"]}"/>')
        else:
            peso = ' font-weight="bold"' if p["bold"] else ""
            transf = f' transform="rotate({p["rot"]} {p["x"]} {p["y"]})"' if p["rot"] else ""
            out.append(f'<text x="{p["x"]}" y="{p["y"]}" font-size="{p["size"]}" '
                       f'text-anchor="{p["anchor"]}"{peso}{transf}>{escape(p["s"])}</text>')
    out.append("</svg>")
    return "".join(out)


# ---------------------------------------------------------------------------
# Saída PDF
# ---------------------------------------------------------------------------
def para_pdf(prims: list[dict], destino) -> None:
    """Desenha o recibo numa página A4 paisagem. `destino` = caminho ou BytesIO."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfgen import canvas

    pw, ph = landscape(A4)
    escala = (pw - 50) / LARGURA
    ox = (pw - LARGURA * escala) / 2
    oy = (ph - ALTURA * escala) / 2

    c = canvas.Canvas(destino, pagesize=(pw, ph))
    c.setTitle("Recibo de Pagamento de Salário")
    c.translate(ox, ph - oy)
    c.scale(escala, -escala)  # passa a usar as coordenadas do layout (y para baixo)

    for p in prims:
        if p["t"] == "rect":
            c.setLineWidth(p["lw"])
            if p["fill"]:
                c.setFillColor(HexColor(p["fill"]))
            c.rect(p["x"], p["y"], p["w"], p["h"], stroke=1 if p["stroke"] else 0, fill=1 if p["fill"] else 0)
            c.setFillColorRGB(0, 0, 0)
        elif p["t"] == "line":
            c.setLineWidth(p["lw"])
            c.line(p["x1"], p["y1"], p["x2"], p["y2"])
        else:
            c.saveState()
            c.translate(p["x"], p["y"])
            if p["rot"]:
                c.rotate(p["rot"])
            c.scale(1, -1)  # texto não pode ficar espelhado
            c.setFont("Helvetica-Bold" if p["bold"] else "Helvetica", p["size"])
            if p["anchor"] == "middle":
                c.drawCentredString(0, 0, p["s"])
            elif p["anchor"] == "end":
                c.drawRightString(0, 0, p["s"])
            else:
                c.drawString(0, 0, p["s"])
            c.restoreState()
    c.showPage()
    c.save()
