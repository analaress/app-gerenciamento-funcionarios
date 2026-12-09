from collections import Counter
from datetime import date

from app.repositories import historico_repository
from app.schemas.historico import (
    HistoricoCriar,
    ResumoHistorico,
    StatusDocumento,
    TipoDocumento,
)
from app.services import historico_recibos


def _quando(registro: dict) -> str:
    """Data usada para ordenar: a última coisa que aconteceu com o documento."""
    if registro.get("_quando"):
        return str(registro["_quando"])[:10]
    data = registro.get("data_envio") or registro.get("data_geracao")
    if not data:
        return "9999-12-31"  # ainda sem data (pendente): fica entre os mais recentes
    return data.isoformat() if isinstance(data, date) else str(data)


def _recibos(busca: str | None, tipo: str | None, status: str | None) -> list[dict]:
    """Recibos da conferência, com os mesmos filtros do histórico."""
    if tipo and tipo != "RECIBO":
        return []
    recibos = historico_recibos.listar()
    if status:
        recibos = [r for r in recibos if r["status"] == status]
    if busca:
        termo = busca.lower()
        recibos = [
            r for r in recibos
            if termo in f'{r["colaborador_nome"]} {r["colaborador_cpf"]} {r["empresa"]}'.lower()
        ]
    return recibos


def listar(
    busca: str | None = None,
    tipo: TipoDocumento | None = None,
    status: StatusDocumento | None = None,
):
    tipo_valor = tipo.value if tipo else None
    status_valor = status.value if status else None

    registros = historico_repository.listar(busca, tipo_valor, status_valor)
    registros += _recibos(busca, tipo_valor, status_valor)

    # recibos e rescisões juntos, do mais recente para o mais antigo
    registros.sort(key=_quando, reverse=True)
    for registro in registros:
        registro.pop("_quando", None)
    return registros


def resumo() -> ResumoHistorico:
    c = historico_repository.contar_por_status()
    c.update(Counter(r["status"] for r in historico_recibos.listar()))
    return ResumoHistorico(
        pendentes=c["PENDENTE"] + c["EM_CONFERENCIA"],
        gerados=c["GERADO"] + c["ENVIADO"],
        enviados=c["ENVIADO"],
        com_erro=c["ERRO_GERACAO"] + c["ERRO_ENVIO"],
        total=sum(c.values()),
    )


def registrar(dados: HistoricoCriar):
    return historico_repository.criar(dados.model_dump())


def atualizar_status(
    documento_id: int,
    status: StatusDocumento | str,
    data_envio: date | None = None,
):
    """Troca o status de um documento. Devolve None se o documento não existir."""
    campos = {"status": StatusDocumento(status).value}
    if data_envio:
        campos["data_envio"] = data_envio
    return historico_repository.atualizar(documento_id, **campos)
