"""Recibos da conferência (pasta conferencia-recibos) no formato do Histórico de documentos.

Os recibos ficam no banco próprio da conferência (recibos.db). Este módulo só LÊ esse banco
e devolve cada recibo como um registro do histórico (tipo RECIBO), para a aba Histórico
mostrar recibos e rescisões juntos. Nada é copiado: o que aparece é sempre o estado atual.
"""
import os
import sqlite3
from datetime import date

from app.core.paths import ROOT_DIR

# o mesmo arquivo que conferencia-recibos/db.py usa
CAMINHO_BANCO = os.environ.get("RECIBOS_DB", str(ROOT_DIR / "conferencia-recibos" / "recibos.db"))

# status da conferência -> status do histórico
STATUS = {
    "pendente": "PENDENTE",
    "em_conferencia": "EM_CONFERENCIA",
    "gerado": "GERADO",
    "enviado": "ENVIADO",
    "erro": "ERRO_ENVIO",
}


def _data(texto: str | None) -> date | None:
    if not texto:
        return None
    try:
        return date.fromisoformat(str(texto)[:10])
    except ValueError:
        return None


def listar() -> list[dict]:
    """Todos os recibos, do mais novo para o mais antigo. Lista vazia se o banco ainda não existir."""
    if not os.path.exists(CAMINHO_BANCO):
        return []
    try:
        con = sqlite3.connect(f"file:{CAMINHO_BANCO}?mode=ro", uri=True)
    except sqlite3.Error:
        return []
    con.row_factory = sqlite3.Row
    try:
        recibos = con.execute(
            """SELECT r.id, r.status, r.atualizado_em, c.nome, c.cpf, e.nome AS empresa,
                      (SELECT MIN(h.data) FROM historico h
                        WHERE h.recibo_id = r.id AND h.acao LIKE 'Conferência confirmada%') AS gerado_em,
                      (SELECT MAX(v.data) FROM envios v
                        WHERE v.recibo_id = r.id AND v.sucesso = 1) AS enviado_em,
                      (SELECT h.responsavel FROM historico h
                        WHERE h.recibo_id = r.id ORDER BY h.id DESC LIMIT 1) AS responsavel
               FROM recibos r
               JOIN colaboradores c ON c.id = r.colaborador_id
               JOIN empresas e ON e.id = c.empresa_id
               ORDER BY r.atualizado_em DESC, r.id DESC"""
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()

    return [
        {
            "id": -r["id"],  # negativo para não confundir com os ids das rescisões
            "colaborador_nome": r["nome"],
            "colaborador_cpf": r["cpf"],
            "empresa": r["empresa"],
            "tipo": "RECIBO",
            "status": STATUS.get(r["status"], "PENDENTE"),
            "referencia": f"recibo-{r['id']}",
            "data_geracao": _data(r["gerado_em"]),
            "data_envio": _data(r["enviado_em"]) if r["status"] == "enviado" else None,
            "usuario_responsavel": r["responsavel"] or "não informado",
            "_quando": r["atualizado_em"] or "",
        }
        for r in recibos
    ]
