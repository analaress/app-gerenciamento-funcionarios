"""Histórico de documentos no banco (SQLite temporário: o colaboradores.db NÃO é tocado)."""
import sqlite3
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models import historico_documento as _modelo_historico  # noqa: F401  (registra a tabela)
from app.repositories import historico_repository
from app.schemas.historico import HistoricoCriar, StatusDocumento, TipoDocumento
from app.services import historico_recibos, historico_service


def _dados(nome, tipo="RESCISAO", status="GERADO", referencia=None, empresa="Alves e Filhos"):
    return HistoricoCriar(
        colaborador_nome=nome,
        colaborador_cpf="11144477735",
        empresa=empresa,
        tipo=tipo,
        status=status,
        referencia=referencia,
        usuario_responsavel="RH Operacional",
    )


def test_historico_no_banco(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'historico.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(historico_repository, "SessionLocal", sessionmaker(bind=engine))
    # sem banco de recibos neste teste (o recibos.db de verdade não é lido)
    monkeypatch.setattr(historico_recibos, "CAMINHO_BANCO", str(tmp_path / "nao-existe.db"))

    try:
        # registrar: recibos e rescisões entram no mesmo histórico
        r1 = historico_service.registrar(_dados("Maria Souza", referencia="rescisao-1"))
        r2 = historico_service.registrar(
            _dados("João Álvares", tipo="RECIBO", status="ENVIADO", empresa="Cunha")
        )
        assert r1["id"] == 1 and r2["id"] == 2

        # os mais recentes primeiro, e os filtros de sempre
        assert [h["id"] for h in historico_service.listar()] == [2, 1]
        assert [h["id"] for h in historico_service.listar(tipo=TipoDocumento.RECIBO)] == [2]
        assert [h["id"] for h in historico_service.listar(status=StatusDocumento.GERADO)] == [1]
        assert [h["id"] for h in historico_service.listar(busca="ÁLVARES")] == [2]  # ignora maiúsculas
        assert [h["id"] for h in historico_service.listar(busca="cunha")] == [2]

        # atualizar status e data
        historico_repository.atualizar(1, status="ENVIADO", data_envio=date(2026, 11, 1))
        atualizado = historico_repository.buscar(1)
        assert atualizado["status"] == "ENVIADO" and atualizado["data_envio"] == date(2026, 11, 1)
        assert historico_repository.atualizar(999, status="GERADO") is None
        assert historico_repository.buscar(999) is None

        # resumo da tela
        resumo = historico_service.resumo()
        assert (resumo.pendentes, resumo.gerados, resumo.enviados, resumo.com_erro, resumo.total) == (0, 2, 2, 0, 2)

        # "reiniciar o servidor": uma sessão nova no mesmo arquivo continua vendo tudo
        monkeypatch.setattr(historico_repository, "SessionLocal", sessionmaker(bind=engine))
        assert len(historico_service.listar()) == 2
        assert historico_service.listar(busca="maria")[0]["referencia"] == "rescisao-1"
    finally:
        engine.dispose()


def _banco_de_recibos(caminho):
    con = sqlite3.connect(caminho)
    con.executescript("""
        CREATE TABLE empresas (id INTEGER PRIMARY KEY, nome TEXT, cnpj TEXT, endereco TEXT);
        CREATE TABLE colaboradores (id INTEGER PRIMARY KEY, empresa_id INTEGER, nome TEXT, cpf TEXT);
        CREATE TABLE recibos (id INTEGER PRIMARY KEY, colaborador_id INTEGER, competencia TEXT,
                              status TEXT, atualizado_em TEXT);
        CREATE TABLE historico (id INTEGER PRIMARY KEY, recibo_id INTEGER, data TEXT, responsavel TEXT,
                                acao TEXT, detalhe TEXT);
        CREATE TABLE envios (id INTEGER PRIMARY KEY, recibo_id INTEGER, data TEXT, responsavel TEXT,
                             canal TEXT, sucesso INTEGER, observacao TEXT);
        INSERT INTO empresas VALUES (1, 'Alfa Comércio', '1', '');
        INSERT INTO colaboradores VALUES (1, 1, 'Luana Souza', '456.328.910-11'), (2, 1, 'Carlos Martins', '321.654.987-22');
        INSERT INTO recibos VALUES (1, 1, '2026-11', 'enviado', '2026-12-05 10:00:00'),
                                   (2, 2, '2026-11', 'pendente', '2026-12-01 09:00:00');
        INSERT INTO historico VALUES (1, 1, '2026-12-04 15:00:00', 'giuliana', 'Conferência confirmada e PDF gerado', ''),
                                     (2, 1, '2026-12-05 10:00:00', 'giuliana', 'Envio registrado', 'Canal: E-mail');
        INSERT INTO envios VALUES (1, 1, '2026-12-05 10:00:00', 'giuliana', 'E-mail', 1, '');
    """)
    con.commit()
    con.close()


def test_historico_mostra_os_recibos_da_conferencia(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'historico.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(historico_repository, "SessionLocal", sessionmaker(bind=engine))
    caminho = str(tmp_path / "recibos.db")
    _banco_de_recibos(caminho)
    monkeypatch.setattr(historico_recibos, "CAMINHO_BANCO", caminho)

    try:
        historico_service.registrar(_dados("Maria Souza", referencia="rescisao-1"))  # rescisão sem datas

        todos = historico_service.listar()
        assert [h["referencia"] for h in todos] == ["rescisao-1", "recibo-1", "recibo-2"]

        enviado = todos[1]
        assert enviado["tipo"] == "RECIBO" and enviado["status"] == "ENVIADO"
        assert enviado["empresa"] == "Alfa Comércio"
        assert enviado["data_geracao"] == date(2026, 12, 4) and enviado["data_envio"] == date(2026, 12, 5)
        assert enviado["usuario_responsavel"] == "giuliana"
        assert "_quando" not in enviado

        # filtros valem para os recibos também
        assert [h["referencia"] for h in historico_service.listar(tipo=TipoDocumento.RECIBO)] == ["recibo-1", "recibo-2"]
        assert historico_service.listar(tipo=TipoDocumento.RESCISAO)[0]["referencia"] == "rescisao-1"
        assert [h["referencia"] for h in historico_service.listar(status=StatusDocumento.PENDENTE)] == ["recibo-2"]
        assert [h["referencia"] for h in historico_service.listar(busca="321.654")] == ["recibo-2"]

        resumo = historico_service.resumo()
        assert (resumo.pendentes, resumo.gerados, resumo.enviados, resumo.com_erro, resumo.total) == (1, 2, 1, 0, 3)
    finally:
        engine.dispose()
