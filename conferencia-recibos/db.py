import os
import sqlite3
from datetime import datetime

DB_PATH = os.environ.get("RECIBOS_DB", os.path.join(os.path.dirname(__file__), "recibos.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS empresas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    cnpj TEXT NOT NULL,
    endereco TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS colaboradores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    empresa_id INTEGER NOT NULL REFERENCES empresas(id),
    codigo TEXT DEFAULT '',
    nome TEXT NOT NULL,
    cpf TEXT NOT NULL,
    cargo TEXT DEFAULT '',
    cbo TEXT DEFAULT '',
    email TEXT DEFAULT '',
    salario_base REAL DEFAULT 0,
    dependentes INTEGER DEFAULT 0,
    vale_transporte REAL DEFAULT 0,
    ativo INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS recibos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    colaborador_id INTEGER NOT NULL REFERENCES colaboradores(id),
    competencia TEXT NOT NULL,            -- AAAA-MM
    status TEXT NOT NULL DEFAULT 'pendente',
    salario_base REAL DEFAULT 0,
    horas_extras REAL DEFAULT 0,
    adicionais REAL DEFAULT 0,
    outros_proventos REAL DEFAULT 0,
    dependentes INTEGER DEFAULT 0,
    vale_transporte REAL DEFAULT 0,
    outros_descontos REAL DEFAULT 0,
    inss_informado REAL,
    irrf_informado REAL,
    observacoes TEXT DEFAULT '',
    liquido REAL DEFAULT 0,
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS historico (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recibo_id INTEGER NOT NULL REFERENCES recibos(id),
    data TEXT NOT NULL,
    responsavel TEXT DEFAULT '',
    acao TEXT NOT NULL,
    detalhe TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS envios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recibo_id INTEGER NOT NULL REFERENCES recibos(id),
    data TEXT NOT NULL,
    responsavel TEXT DEFAULT '',
    canal TEXT NOT NULL,
    sucesso INTEGER NOT NULL,
    observacao TEXT DEFAULT ''
);
"""


def agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def iniciar_banco(com_exemplos: bool = True) -> None:
    con = conectar()
    con.executescript(SCHEMA)
    vazio = con.execute("SELECT COUNT(*) FROM empresas").fetchone()[0] == 0
    if vazio and com_exemplos:
        _popular_exemplos(con)
    con.commit()
    con.close()


def _popular_exemplos(con: sqlite3.Connection) -> None:
    empresas = [
        ("Alfa Comércio Ltda", "12.345.678/0001-95", "Rua das Flores, 120 - Centro - São Paulo/SP"),
        ("Beta Serviços S.A.", "98.765.432/0001-10", "Av. Paulista, 1500 - Bela Vista - São Paulo/SP"),
    ]
    con.executemany("INSERT INTO empresas (nome, cnpj, endereco) VALUES (?, ?, ?)", empresas)
    colaboradores = [
        (1, "0001", "Mariana Alves Costa", "123.456.789-09", "Atendente", "4221-05", "mariana@exemplo.com", 3500, 0, 0),
        (2, "0002", "Beatriz Nogueira Lima", "987.533.447-00", "Gerente Financeira", "1231-05", "beatriz@exemplo.com", 9200, 2, 0),
        (1, "0003", "Luana Ferreira Souza", "456.328.910-11", "Coordenadora de RH", "1422-05", "luana@exemplo.com", 5400, 0, 0),
        (1, "0004", "Carlos Eduardo Martins", "321.654.987-22", "Auxiliar Administrativo", "4110-10", "carlos@exemplo.com", 2300, 1, 138),
    ]
    con.executemany(
        """INSERT INTO colaboradores (empresa_id, codigo, nome, cpf, cargo, cbo, email,
           salario_base, dependentes, vale_transporte) VALUES (?,?,?,?,?,?,?,?,?,?)""",
        colaboradores,
    )
