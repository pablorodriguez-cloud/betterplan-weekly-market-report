"""
Cache local en SQLite para series históricas.

Evita re-descargar todo el histórico cada corrida. Esquema:

  prices(instrument_key TEXT, date TEXT, value REAL,
         PRIMARY KEY (instrument_key, date))

Las fechas se almacenan como ISO 'YYYY-MM-DD'. Los valores son float.
"""
from __future__ import annotations
import sqlite3
from pathlib import Path
from datetime import date, datetime
from typing import Iterable
import pandas as pd

from src.config import CACHE_DIR

DB_PATH = CACHE_DIR / "market_data.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS prices (
            instrument_key TEXT NOT NULL,
            date TEXT NOT NULL,
            value REAL NOT NULL,
            PRIMARY KEY (instrument_key, date)
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_prices_key_date
        ON prices(instrument_key, date)
    """)
    return conn


def upsert(instrument_key: str, series: pd.Series) -> int:
    """
    Inserta o actualiza una serie de precios para un instrumento.

    `series` debe tener un DatetimeIndex y valores float.
    Retorna el número de filas afectadas.
    """
    if series.empty:
        return 0

    rows = []
    for dt, val in series.dropna().items():
        if isinstance(dt, (datetime, pd.Timestamp)):
            dt = dt.date()
        rows.append((instrument_key, dt.isoformat(), float(val)))

    with _connect() as conn:
        conn.executemany(
            """
            INSERT INTO prices (instrument_key, date, value)
            VALUES (?, ?, ?)
            ON CONFLICT(instrument_key, date) DO UPDATE SET value = excluded.value
            """,
            rows,
        )
    return len(rows)


def load(instrument_key: str,
         start: date | None = None,
         end: date | None = None) -> pd.Series:
    """Carga una serie del cache. Retorna pd.Series indexada por fecha."""
    query = "SELECT date, value FROM prices WHERE instrument_key = ?"
    params: list = [instrument_key]
    if start:
        query += " AND date >= ?"
        params.append(start.isoformat())
    if end:
        query += " AND date <= ?"
        params.append(end.isoformat())
    query += " ORDER BY date ASC"

    with _connect() as conn:
        df = pd.read_sql_query(query, conn, params=params, parse_dates=["date"])
    if df.empty:
        return pd.Series(dtype=float)
    s = df.set_index("date")["value"]
    s.index = pd.Index([d.date() if hasattr(d, 'date') else d for d in s.index])
    s.name = instrument_key
    return s


def latest_date(instrument_key: str) -> date | None:
    """Última fecha disponible en cache para un instrumento."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT MAX(date) FROM prices WHERE instrument_key = ?",
            (instrument_key,),
        ).fetchone()
    if row and row[0]:
        return date.fromisoformat(row[0])
    return None


def clear(instrument_key: str | None = None) -> None:
    """Vacía el cache (todo o un instrumento específico)."""
    with _connect() as conn:
        if instrument_key:
            conn.execute("DELETE FROM prices WHERE instrument_key = ?", (instrument_key,))
        else:
            conn.execute("DELETE FROM prices")
