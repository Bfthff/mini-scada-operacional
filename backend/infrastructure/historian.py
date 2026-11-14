"""Historiador de séries temporais baseado em SQLite (Historian)."""

import sqlite3
from datetime import datetime

from config import DB_PATH, HISTORICO_LIMITE_PADRAO


def init_db(db_path: str = DB_PATH) -> None:
    """Inicializa a tabela de leituras e o índice composto por ponto e ordem de inserção."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS leituras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ponto TEXT NOT NULL,
                valor REAL NOT NULL,
                timestamp TEXT NOT NULL
            )
            """
        )
        # Acelera consultas de série temporal por tag (ORDER BY id DESC LIMIT N)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_leituras_ponto_id "
            "ON leituras (ponto, id DESC)"
        )
        conn.commit()
    finally:
        conn.close()


def salvar_leitura(ponto: str, valor: float, db_path: str = DB_PATH) -> None:
    """Persiste uma leitura de ponto com timestamp ISO-8601 no historiador."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO leituras (ponto, valor, timestamp) VALUES (?, ?, ?)",
            (ponto, valor, datetime.now().isoformat()),
        )
        conn.commit()
    finally:
        conn.close()


def buscar_historico(
    ponto: str,
    limite: int = HISTORICO_LIMITE_PADRAO,
    db_path: str = DB_PATH,
) -> list[dict]:
    """Retorna as últimas leituras de um ponto em ordem cronológica (mais antigo primeiro)."""
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.execute(
            "SELECT valor, timestamp FROM leituras WHERE ponto = ? "
            "ORDER BY id DESC LIMIT ?",
            (ponto, limite),
        )
        linhas = cur.fetchall()
    finally:
        conn.close()

    return [{"valor": valor, "timestamp": ts} for valor, ts in reversed(linhas)]
