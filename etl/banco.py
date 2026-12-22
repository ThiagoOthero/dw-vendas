"""Conexão com o SQL Server e criação do banco."""
import os
import re
from pathlib import Path

import pyodbc

# No Linux o pool reaproveita a conexão com o modo de transação antigo: uma conexão
# autocommit podia voltar com transação aberta e travar a carga seguinte.
pyodbc.pooling = False

PASTA_SQL = Path(__file__).parent.parent / "sql"


def conectar(banco=None, autocommit=False):
    servidor = os.getenv("DW_SERVIDOR", "localhost,14333")
    usuario = os.getenv("DW_USUARIO", "sa")
    senha = os.getenv("DW_SENHA")
    # sem senha, usa a autenticação do Windows
    acesso = f"UID={usuario};PWD={{{senha}}}" if senha else "Trusted_Connection=yes"
    driver = os.getenv("DW_DRIVER", "ODBC Driver 18 for SQL Server")
    criptografia = os.getenv("DW_CRIPTOGRAFIA", "yes")  # LocalDB só aceita "no"
    return pyodbc.connect(
        f"DRIVER={{{driver}}};SERVER={servidor};DATABASE={banco or nome_banco()};"
        f"{acesso};Encrypt={criptografia};TrustServerCertificate=yes",
        autocommit=autocommit,
        timeout=15,
    )


def nome_banco():
    nome = os.getenv("DW_BANCO", "dw_vendas")
    if not re.fullmatch(r"\w+", nome):
        raise ValueError(f"nome de banco inválido: {nome}")
    return nome


def criar_banco():
    """Cria o banco se não existir e aplica os scripts. Pode rodar de novo sem problema."""
    con = conectar("master", autocommit=True)
    con.execute(f"IF DB_ID('{nome_banco()}') IS NULL CREATE DATABASE [{nome_banco()}]")
    con.close()

    con = conectar(autocommit=True)
    for arquivo in sorted(PASTA_SQL.glob("*.sql")):
        for lote in re.split(r"(?im)^\s*GO\s*$", arquivo.read_text(encoding="utf-8")):
            if lote.strip():
                con.execute(lote)
    con.execute("EXEC dw.CargaDimData '20230101', '20271231'")
    con.close()
